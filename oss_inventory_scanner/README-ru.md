# oss-inventory-scanner

`oss-inventory-scanner` - локальный Python-сканер, который обследует Linux-хост и возвращает инвентаризацию OSS в CSV-формате с разделителем `;`.

Компонент отвечает только за сбор данных. Он не устанавливает сервисы, не запускает Ansible-задачи и сам не публикует HTTP-метрики.

## Файлы

```text
oss_inventory_scanner/
  __init__.py
  oss_inventory.py
  prometheus.py
  README.md
  README-ru.md
  CHANGELOG.md
  CHANGELOG-ru.md
  diagramms/
collect_oss_info.py
collect_oss_info.sh
```

`oss_inventory.py` - каноническая реализация сканера для локального CLI и exporter.

`prometheus.py` содержит helpers для формирования Prometheus text exposition. Exporter переиспользует эти helpers. Исторический конвертер `roles/oss-inventory/files/oss_csv_to_prom.py` остается частью Ansible-роли, которая производит CSV.

Ansible-модуль `roles/oss-inventory/library/collect_oss_version.py` использует `roles/oss-inventory/module_utils/oss_inventory.py` как vendored copy для транспорта Ansible-модуля. При изменении логики сканера эту копию нужно синхронизировать с `oss_inventory_scanner/oss_inventory.py`.

## CLI

Запуск сканирования по умолчанию:

```bash
./collect_oss_info.py
```

Сканирование выбранного ПО:

```bash
./collect_oss_info.py --software nginx,openssh,postgresql
```

Частые флаги:

- `--skip-port`
- `--no-filesystem-scan`
- `--skip-containers`
- `--scan-home`
- `--is`
- `--env`
- `--group`
- `--nodename`

## Вывод

```text
nodename;os;appname;version;binpath;informsys;env;group;bindip;port;tls;run;details;scandate
```

Синтетическая строка `opsys` описывает host-level данные:

- `version`: ОС/релиз;
- `binpath`: количество CPU;
- `port`: объем RAM с суффиксом `MB`;
- `tls`: размер диска с суффиксом `GB`;
- `details`: тип хоста и виртуализация.

## Порядок сбора данных

Scanner строит одну in-memory inventory и последовательно обогащает ее из нескольких источников. Более поздние источники могут добавить runtime-детали к ПО, найденному более ранними источниками.

1. Формирование списка ПО.

   Если `--software` не задан, scanner использует встроенный список OSS по умолчанию. Имена приводятся к каноническому виду: например, `postgres` становится `postgresql`, `httpd` становится `apache`, а выбранные `python`/`pip` расширяются до versioned runtime names.

2. Сбор данных из package manager.

   Scanner использует первый доступный поддерживаемый package manager:

   - `dpkg-query`;
   - `rpm`;
   - `apk`;
   - `pacman`.

   Package records дают установленное ПО и версии пакетов. Служебные пакеты вроде libraries, headers, locale packages, clients, docs и plugins отфильтровываются, если они не являются отслеживаемым runtime или CLI. Scanner пытается определить основной binary path из списка файлов пакета.

3. Сбор запущенных процессов.

   Процессы читаются из `/proc`. Если metadata из `/proc` неполная, scanner добавляет fallback через `ps auxww`. Он пропускает собственный процесс, известные helper processes, container processes, container filesystem paths и binaries из `/home`, если не включен `--scan-home`.

   Для процесса, принадлежащего пакету, scanner использует package ownership и package version. Для unmanaged processes ПО определяется по executable path или имени команды, а версия проверяется запуском binary с известными безопасными version flags.

4. Сбор слушающих портов.

   Если не задан `--skip-port`, scanner читает listeners через `ss -H -ltnup`. Если `ss` недоступен или не вернул данные, используется fallback через `/proc/net/tcp`, `/proc/net/tcp6`, `/proc/net/udp` и `/proc/net/udp6`, затем socket inodes сопоставляются с PID через `/proc/<pid>/fd`.

   TCP listeners локально проверяются для классификации соединения как `tls`, `mtls`, `plain` или `unknown`. UDP listeners получают `unknown`.

5. Обработка Docker published ports.

   Процесс `docker-proxy` сам по себе не выводится как ПО. Если container scanning включен, scanner разбирает аргументы proxy, находит целевой container через `docker inspect`, выводит software/version из container image и формирует строку вида `container:docker:<name>`. `--skip-containers` отключает такой вывод.

6. Filesystem discovery.

   Если не задан `--no-filesystem-scan`, scanner ищет unmanaged executable binaries. Он комбинирует результаты `locate` и ограниченный обход `/usr/bin`, `/usr/sbin`, `/usr/local/bin`, `/usr/local/sbin`, `/opt` и `/srv`. `/home` включается только с `--scan-home`. NAS/network filesystem mount points вроде NFS, CIFS/SMB, SSHFS, CephFS, GlusterFS, S3FS, autofs-backed network trees и похожих ФС пропускаются по умолчанию.

   Файлы, принадлежащие пакетам, пропускаются, потому что они уже обработаны package-manager этапом. Unmanaged binaries проверяются на версию и помечаются `details=source=filesystem`.

7. Добавление синтетической строки `opsys`.

   Scanner добавляет в начало одну host-level строку с `appname=opsys`. В ней находятся ОС/релиз, количество logical CPU, RAM, суммарная емкость block devices и сведения virtual/physical host. Exporter change tracking трактует эту строку как host data, а не как OSS software.

## Дедупликация

Scanner отдельно хранит установленные экземпляры, запущенные экземпляры и listener rows, затем объединяет их в отсортированный вывод.

Основная identity экземпляра:

```text
software, version, binary_path
```

Listener rows дополнительно содержат `bindip`, `port` и `tls`. Package-only строки с тем же software/version/path, что и listener row, подавляются. Non-service tools вроде `python`, `pip`, `openssl`, `kubectl` и похожие CLI/runtime entries получают `run=na` вместо `yes` или `no`.

## Ограничения и допущения

- Scanner ориентирован на Linux и зависит от `/proc`, `/sys` и распространенных Linux package managers.
- Определение версии является best-effort. Если package metadata и известные version commands не помогли, версия становится `unknown`.
- Определение TLS является best-effort и выполняется локально. Firewalls, bind addresses, protocol-specific handshakes или client-certificate requirements могут дать `unknown`, `plain` или `mtls`.
- Filesystem discovery проверяет только известные корни и executable filenames из выбранного/дефолтного списка ПО.
- `locate` может быть устаревшим; прямой обход файловой системы используется как второй источник.
- Пути `/home` по умолчанию пропускаются, чтобы не выводить user-local tools и virtual environments. Для включения используйте `--scan-home`.
- NAS/network filesystem mount points по умолчанию пропускаются при filesystem discovery, включая пути, найденные через `locate`.
- Container detection фокусируется на host-visible processes и Docker published ports. Полная Kubernetes или CRI inventory не выполняется.
- Размер дисков считается как сумма non-loop block devices из `/sys/block`; logical volumes, mounts и quotas отдельно не моделируются.
- Scanner не хранит состояние и сам не определяет изменения. Change tracking принадлежит `oss-inventory-exporter`.

## Диаграммы

- `diagramms/01-scanner-pipeline.puml`: pipeline сбора данных.
- `diagramms/01-scanner-pipeline-ru.puml`: русская версия диаграммы.
