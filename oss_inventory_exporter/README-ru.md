# oss-inventory-exporter

`oss-inventory-exporter` - самостоятельный HTTP/HTTPS Prometheus exporter для целевого сервера. Он периодически вызывает `oss-inventory-scanner`, сохраняет последний успешный результат в памяти и на диске, а затем отдает его через `/metrics`.

Компонент отвечает за runtime-поведение exporter. Ansible-роль установки вынесена отдельно: `roles/oss-inventory-exporter`.

## Файлы

```text
oss_inventory_exporter/
  oss-inventory-exporter.py
  README.md
  README-ru.md
  CHANGELOG.md
  CHANGELOG-ru.md
  diagramms/
oss_inventory_scanner/
  __init__.py
  oss_inventory.py
  prometheus.py
```

Layout после установки ролью:

```text
/opt/oss-inventory-exporter/
  oss-inventory-exporter.py
  oss_inventory_scanner/
    __init__.py
    oss_inventory.py
    prometheus.py
```

## Ручной запуск

Подготовить временный runtime-каталог:

```bash
mkdir -p /tmp/oss-inventory-exporter /tmp/oss-inventory-exporter-cache

cp oss_inventory_exporter/oss-inventory-exporter.py /tmp/oss-inventory-exporter/
cp -r oss_inventory_scanner /tmp/oss-inventory-exporter/
```

Запустить HTTP exporter:

```bash
python3 /tmp/oss-inventory-exporter/oss-inventory-exporter.py \
  --bind-ip 0.0.0.0 \
  --port 9118 \
  --scheme http \
  --scan-interval 86400 \
  --cache-csv /tmp/oss-inventory-exporter-cache/oss-inventory.csv \
  --cache-prom /tmp/oss-inventory-exporter-cache/oss-inventory.prom
```

Проверить метрики:

```bash
curl http://127.0.0.1:9118/metrics
```

Один scan и выход:

```bash
python3 /tmp/oss-inventory-exporter/oss-inventory-exporter.py \
  --once \
  --cache-csv /tmp/oss-inventory-exporter-cache/oss-inventory.csv \
  --cache-prom /tmp/oss-inventory-exporter-cache/oss-inventory.prom
```

HTTPS mode:

```bash
python3 /tmp/oss-inventory-exporter/oss-inventory-exporter.py \
  --scheme https \
  --tls-cert-file /etc/oss-inventory-exporter/tls.crt \
  --tls-key-file /etc/oss-inventory-exporter/tls.key
```

## Метрики

Метрики инвентаризации совпадают с форматом CSV-конвертера:

- `oss_version_and_port`
- `oss_version`

Базовые labels для новых метрик: `nodename`, `env`, `is`, `group`. CSV-колонка `informsys` в Prometheus становится label `is`; синтетические labels `new_instance` и `new_job` не используются.

Внутренние метрики exporter:

- `oss_inventory_scan_success`
- `oss_inventory_last_success_timestamp`
- `oss_inventory_last_scan_duration_seconds`
- `oss_inventory_rows_seen_total`
- `oss_inventory_apps_seen_total`
- `oss_inventory_scan_errors_total`
- `oss_inventory_last_changes_tracked_total`

Метрики отслеживания изменений:

- `oss_inventory_software_fingerprint`
- `oss_inventory_host_fingerprint`
- `oss_inventory_host_info`
- `oss_inventory_host_cpu_cores`
- `oss_inventory_host_ram_mb`
- `oss_inventory_host_disk_gb`
- `oss_inventory_last_change_timestamp`

## Дисковый кеш

Файлы:

```text
oss-inventory.csv
oss-inventory.prom
state.json
```

`state.json` хранит последний нормализованный snapshot хоста/ПО и текущие last-change records.

Опции change tracking:

```text
--state-json
```

Первый запуск инициализирует `state.json` как baseline и не отдает last-change metrics.

Software fingerprint включает `appname`, `version` и `binpath`; синтетическая строка `opsys` исключена и представлена отдельными host metrics.

## Логика отслеживания изменений

Exporter сам отслеживает изменения; Prometheus только забирает уже готовые метрики.

При старте exporter пытается загрузить существующий `.prom` cache, чтобы `/metrics` мог отдавать последнюю успешную инвентаризацию до завершения первого нового scan. Затем каждый scan выполняет один и тот же порядок:

1. Локально запускает `oss-inventory-scanner` и получает CSV-строки.
2. Записывает `oss-inventory.csv`.
3. Формирует обычные inventory metrics `oss_version_and_port` и `oss_version` в `oss-inventory.prom`.
4. Разбирает те же CSV-строки в нормализованный runtime snapshot.
5. Загружает предыдущий `state.json`.
6. Сравнивает предыдущий и текущий snapshots и обновляет текущие last-change records.
7. Атомарно заменяет `state.json` текущим snapshot и last-change state.
8. Обновляет in-memory metrics, которые отдает `/metrics`.

Если scan завершается ошибкой, exporter продолжает отдавать предыдущий успешный cache. Self-metric `oss_inventory_scan_success` становится `0`, а `oss_inventory_scan_errors_total` увеличивается.

Первый запуск с пустым `state.json` создает baseline и не генерирует records `added`. Это защищает от ситуации, когда первый scrape создает change record для каждого установленного приложения.

## Идентичность изменений ПО

Change tracking ПО исключает синтетическую строку `appname="opsys"`. Экземпляр ПО определяется ключом:

```text
(appname, binpath)
```

Software fingerprint считается по отсортированным tuple:

```text
appname, version, binpath
```

Это означает:

- новый `(appname, binpath)` обновляет `oss_inventory_last_change_timestamp` с `change_type="added"`, `previous_version="absent"` и `current_version="<version>"`;
- исчезнувший `(appname, binpath)` обновляет ее с `change_type="removed"`, `previous_version="<version>"` и `current_version="absent"`;
- тот же `(appname, binpath)` с другой версией обновляет ее с `change_type="version_changed"`, `previous_version="<old>"` и `current_version="<new>"`;
- изменение `binpath` отображается как `removed` для старого пути и `added` для нового пути.

`oss_inventory_last_change_timestamp` не является таблицей истории. Она хранит текущее last-change state для каждой отслеживаемой software identity. Более позднее изменение того же `(appname, binpath)` заменяет предыдущие labels и timestamp в output exporter-а.

Exporter не пытается угадывать, что два пути являются переименованием. Это небезопасно, если на host есть несколько экземпляров одного приложения.

## Идентичность host-level изменений

Scanner отдает одну синтетическую строку `opsys`. Exporter преобразует ее в host-level поля, а не считает обычным ПО:

| Источник `opsys` | Host field |
| --- | --- |
| CSV `os` | `os` |
| CSV `version` | `os_version` |
| CSV `binpath` | `cpu_cores` |
| CSV `port` | `ram_mb` |
| CSV `tls` | `disk_gb` |
| ключ `host_type` из CSV `details` | `host_type` |
| ключ `virt` из CSV `details` | `virt` |

Host fingerprint строится из этих полей. Смена ОС, изменение количества CPU, изменение RAM, изменение размера дисков, изменение virtualization/host type обновляют `oss_inventory_last_change_timestamp` с `change_scope="host"`, `change_type="host_changed"`, `field`, `previous_value` и `current_value`.

## Логика dashboard изменений

`grafana/oss-inventory-changes.dashboard.json` построен на метриках exporter-а, а не на `changes(oss_version...)`. В обычных inventory metrics значением является время scan, поэтому `changes(oss_version_and_port[...])` показывал бы изменение timestamp каждого scan, а не реальные изменения инвентаризации.

Dashboard использует:

```promql
changes(oss_inventory_software_fingerprint{env=~"$env",is=~"$is",nodename=~"$nodename"}[$__range]) > 0
```

чтобы показать servers, где менялись состав ПО, версия или `binpath`.

Он использует:

```promql
changes(oss_inventory_host_fingerprint{env=~"$env",is=~"$is",nodename=~"$nodename"}[$__range]) > 0
```

чтобы показать servers, где менялись host-level данные из `opsys`.

Текущие last-change records выводятся instant query:

```promql
oss_inventory_last_change_timestamp{env=~"$env",is=~"$is",nodename=~"$nodename"} * 1000
```

Значение метрики - timestamp scan, на котором текущее last-change state впервые обнаружено. Детали находятся в labels: предыдущая/текущая версия ПО или host value. Dashboard также считает текущие records по `change_scope` и `change_type`:

```promql
count by (change_scope, change_type) (
  oss_inventory_last_change_timestamp{env=~"$env",is=~"$is",nodename=~"$nodename"}
)
```

Ограничения:

- labels вроде `previous_version`, `current_version`, `previous_value` и `current_value` все еще создают новую Prometheus series при смене текущего last-change state;
- удаление `state.json` сбрасывает baseline;
- старые last-change labels могут оставаться в Prometheus TSDB до истечения retention Prometheus, но exporter отдает только текущее last-change state;
- изменения становятся видны только после успешного scan и scrape Prometheus.

## Диаграммы

- `diagramms/01-exporter-runtime.puml`: запуск, scan, кеш и scrape.
- `diagramms/01-exporter-runtime-ru.puml`: русская версия диаграммы.
