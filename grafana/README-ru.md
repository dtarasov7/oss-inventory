# Grafana Dashboards

Dashboards рассчитаны на Grafana v11+ и Prometheus 2.5.x+.

## Файлы

- `oss-inventory-table.dashboard.json`: текущая таблица OSS inventory.
- `oss-inventory-changes.dashboard.json`: изменения состава OSS, версий, `binpath` и host-level данных.

## Переменные

Оба dashboard используют:

- `datasource`: Prometheus datasource.
- `env`: multi-value, label `env`.
- `is`: multi-value, label `is`.
- `nodename`: multi-value, label `nodename`.

## Совместимость с Prometheus

PromQL-запросы намеренно совместимы с Prometheus 2.5.x+:

- обычные label selectors;
- `changes()`;
- `count by (...)`;
- `time()`;
- без modifier `@`;
- без subqueries;
- без `last_over_time` / `present_over_time`.

## Требуемые метрики

Dashboard с таблицей использует существующие inventory metrics:

- `oss_version_and_port`
- `oss_version`

Dashboard изменений требует метрики `oss-inventory-exporter` v1.2.0+:

- `oss_inventory_software_fingerprint`
- `oss_inventory_host_fingerprint`
- `oss_inventory_host_info`
- `oss_inventory_host_cpu_cores`
- `oss_inventory_host_ram_mb`
- `oss_inventory_host_disk_gb`
- `oss_inventory_last_change_timestamp`
- `oss_inventory_last_changes_tracked_total`

## Логика dashboard

`oss-inventory-table.dashboard.json` показывает текущее состояние. Он использует instant Prometheus queries к `oss_version_and_port`:

- `appname!="opsys"` для основной таблицы ПО;
- `appname="opsys"` для таблицы host row.

Значение метрики - timestamp scan. Dashboard умножает его на `1000`, чтобы Grafana отображала значение как datetime column.

`oss-inventory-changes.dashboard.json` показывает изменения. Он не использует `changes()` поверх `oss_version` или `oss_version_and_port`, потому что значения этих metrics являются timestamps scan и меняются при каждом успешном scan.

Логические блоки dashboard:

| Panel | Назначение query |
| --- | --- |
| Servers With OSS Changes | `changes(oss_inventory_software_fingerprint[$__range]) > 0` находит hosts, где менялись состав ПО, версия или `binpath`. |
| Servers With Host Changes | `changes(oss_inventory_host_fingerprint[$__range]) > 0` находит hosts, где менялись ОС, ресурсы или virtualization data из `opsys`. |
| Current Last Changes | Показывает текущие records `oss_inventory_last_change_timestamp` с предыдущей/текущей версией ПО или host value. |
| Current Last Changes By Type | Считает текущие last-change records по `change_scope` и `change_type`. |
| Exporter Last Success Age | Показывает freshness через `time() - oss_inventory_last_success_timestamp`. |

Все фильтры dashboard используют regex matchers вроде `env=~"$env"`, чтобы корректно работали multi-value variables и `All`.

Таблица last-change не является таблицей истории. Она показывает текущее previous/current состояние, сохраненное exporter-ом. Fingerprint panels по-прежнему используют range data Prometheus, чтобы показать, видел ли Prometheus изменение fingerprint внутри выбранного time range.
