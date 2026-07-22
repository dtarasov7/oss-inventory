# Роль oss-inventory

## Назначение

`oss-inventory` собирает инвентаризацию установленного и запущенного OSS ПО на целевых Linux-хостах и сохраняет результат в CSV-файлы на control node. Роль предназначена для регулярного технического учета приложений, runtime-компонентов, инфраструктурных сервисов и системного окружения без изменения состояния целевых хостов.

Роль поставляет собственный Ansible-модуль `collect_oss_version` и общий код сбора в `module_utils`, поэтому для использования роли не требуется отдельно раскладывать файлы в глобальные каталоги `library/` и `module_utils/`.

Результат сохраняется по одному файлу на каждый host из inventory. Имя файла формируется как:

```text
<inventory_hostname>.csv
```

Каталог сохранения задается переменной `oss_inventory_output_dir`.

## Переменные

Все переменные роли начинаются с префикса `oss_inventory_`.

| Переменная | Значение по умолчанию | Описание |
| --- | --- | --- |
| `oss_inventory_output_dir` | `{{ playbook_dir }}/output` | Каталог на control node, куда сохраняются CSV-файлы. |
| `oss_inventory_skip_containers` | `false` | Не собирать информацию о приложениях, обнаруженных в контейнерах. |
| `oss_inventory_skip_filesystem` | `false` | Не выполнять сканирование файловой системы для поиска бинарников. |
| `oss_inventory_skip_port` | `false` | Не собирать прослушиваемые порты. |
| `oss_inventory_scan_home` | `false` | Учитывать пути из `/home` при анализе процессов и файловой системы. |
| `oss_inventory_no_headers` | `false` | Не добавлять строку заголовка в CSV. Обычно лучше оставить `false`. |
| `oss_inventory_is` | `nd` | Значение для CSV-поля `informsys`. |
| `oss_inventory_env` | `nd` | Значение для CSV-поля `env`. |
| `oss_inventory_group` | `nd` | Значение для CSV-поля `group`. |
| `oss_inventory_software` | `[]` | Список приложений для сбора. Пустой список означает встроенный список по умолчанию. |
| `oss_inventory_clean_output_dir` | `false` | Удалять `oss_inventory_output_dir` при явном запуске `--tags clean`. |

Те же переменные кратко прокомментированы в `defaults/main.yml`.

Filesystem discovery по умолчанию пропускает NAS/network filesystem mount points, включая NFS, CIFS/SMB, SSHFS, CephFS, GlusterFS, S3FS, autofs-backed network trees и похожие ФС. Это поведение применяется и к путям, найденным через `locate`.

## Теги

| Тег | Что выполняет |
| --- | --- |
| `oss-inventory` | Все задачи роли. |
| `pre-req` | Проверка параметров роли. |
| `user` | Создание output directory на control node. |
| `install` | Проверка bundled Ansible module files. |
| `ssl` | No-op TLS stage, роль TLS не настраивает. |
| `config` | Сбор inventory и сохранение CSV. |
| `clean` | Явная очистка через `--tags clean`. |
| `oss-inventory-output` | Создание каталога для CSV на control node. |
| `oss-inventory-collect` | Запуск сбора инвентаризации на целевом хосте. |
| `oss-inventory-save` | Сохранение CSV-файла на control node. |

## Пример inventory

```ini
[oss_hosts]
redos1 ansible_host=192.0.2.11 ansible_user=ansible
redos2 ansible_host=192.0.2.12 ansible_user=ansible
```

Для локальной проверки:

```ini
[oss_hosts]
localhost ansible_connection=local
```

## Пример playbook

```yaml
---
- name: Collect OSS inventory
  hosts: oss_hosts
  gather_facts: false

  vars:
    oss_inventory_output_dir: "{{ playbook_dir }}/output"
    oss_inventory_skip_port: false
    oss_inventory_skip_filesystem: false
    oss_inventory_is: billing
    oss_inventory_env: prod
    oss_inventory_group: frontend
    oss_inventory_software:
      - nginx
      - openssh
      - postgresql

  roles:
    - role: oss-inventory
```

Запуск:

```bash
ansible-playbook -i inventory.ini playbook.yml
```

После выполнения в `oss_inventory_output_dir` появятся файлы:

```text
redos1.csv
redos2.csv
```

## Структура поставки модуля

Роль содержит custom module и vendored `module_utils` внутри себя:

```text
roles/oss-inventory/library/collect_oss_version.py
roles/oss-inventory/module_utils/oss_inventory.py
roles/oss-inventory/module_utils/__init__.py
```

При подключении роли Ansible автоматически добавляет эти пути в область поиска модулей роли.

Канонический scanner для локального CLI и exporter runtime находится в `../../oss_inventory_scanner/oss_inventory.py`. Копия в `module_utils` нужна для доставки custom module на target host средствами Ansible; при изменении scanner logic ее нужно синхронизировать.

## Molecule

Для роли создан Molecule-сценарий `default`:

```text
roles/oss-inventory/molecule/default/
```

Сценарий использует Docker driver и заранее подготовленный образ:

```yaml
image: molecule_local/redos:7.3.6
pre_build_image: true
```

`converge.yml` запускает роль внутри контейнера RED OS с ограниченным набором параметров:

- `oss_inventory_skip_containers: true`
- `oss_inventory_skip_filesystem: true`
- `oss_inventory_skip_port: true`
- `oss_inventory_is: molecule`
- `oss_inventory_env: test`
- `oss_inventory_group: default`
- `oss_inventory_software: [python]`

`verify.yml` проверяет, что CSV-файл создан, не пустой, содержит заголовок `nodename;os;appname;version;binpath;informsys;env;group;bindip;port;tls;run;details;scandate`, имя inventory host и значения `molecule/test/default`.

Явная очистка доступна через `--tags clean`. Каталог вывода удаляется только если `oss_inventory_clean_output_dir: true`.

Запуск Molecule:

```bash
cd roles/oss-inventory
molecule test
```

## Конвертер CSV в Prometheus

В каталоге `files/` поставляется вспомогательный скрипт:

```text
roles/oss-inventory/files/oss_csv_to_prom.py
roles/oss-inventory/files/README.md
```

Скрипт конвертирует CSV-файлы, созданные ролью, в Prometheus textfile:

```bash
./oss_csv_to_prom.py /path/to/output --output /var/lib/node_exporter/textfile_collector/oss.prom
```

Он формирует две метрики:

- `oss_version_and_port`: полный набор labels;
- `oss_version`: сокращенный набор labels без `binpath`, `bindip`, `details`, `port` и `tls`.

CSV-поле `nodename` становится label `nodename`, `os` остается `os`, `informsys` становится label `is`, а `env` остается `env`. Подробное описание конвертера находится в `files/README.md`.

## Диаграммы

- `diagramms/01-role-flow.puml`: поток выполнения роли.
