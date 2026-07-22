# Журнал изменений

## [1.2.0] - 2026-07-02

### Изменено

- Из Prometheus-метрик инвентаризации удалены labels `new_instance` и `new_job`.
- Prometheus label `new_env` переименован в `env`.
- Prometheus label `informsys` переименован в `is`; CSV-колонка остается `informsys`.
- Retained change-event metrics заменены текущей last-change state metric `oss_inventory_last_change_timestamp`.
- Grafana dashboards и документация обновлены под новые labels.
- Для README, CHANGELOG и PlantUML-диаграмм сущностей добавлены русские копии `*-ru`.

## [1.1.0] - 2026-07-02

### Изменено

- Проект разделен на четыре явные сущности: scanner, CSV-роль сбора, exporter runtime и роль установки exporter-а.
- Канонический исходный код scanner-а перенесен в `oss_inventory_scanner/`.
- Runtime exporter-а перенесен в `oss_inventory_exporter/`.
- Корневой README преобразован в карту проекта; для каждой сущности добавлены README, CHANGELOG и диаграммы.
- Роль `oss-inventory-exporter` теперь устанавливает runtime из отдельных компонентных каталогов.

### Добавлено

- Tagged cleanup path `never,clean` для удаления exporter-а ролью.
- Stateful tracking изменений exporter-а через `state.json`.
- Host-level метрики из synthetic строки `opsys`.
- Software и host fingerprints для поиска изменений через Prometheus 2.5.x-compatible PromQL.
- Метрики текущего last-change state с timestamp обнаружения.
- JSON-файлы dashboards для Grafana v11+: текущая инвентаризация и tracking изменений.

## [1.0.0] - 2026-07-01

### Добавлено

- Сборщик OSS-инвентаризации Linux-хостов через CLI и Ansible-модуль.
- Общий движок `oss_inventory` для сбора данных из пакетных менеджеров, процессов, портов, контейнеров, сканирования файловой системы, а также строки ОС и ресурсов хоста.
- Конвертер `oss_csv_to_prom.py` для каталогов CSV с метриками `oss_version_and_port` и `oss_version`.
- HTTP/HTTPS Prometheus exporter `oss-inventory-exporter.py` со сканированием при запуске и по расписанию, внутренним кешем, дисковым CSV/Prometheus-кешем и endpoint `/metrics`.
- Ansible-роль `oss-inventory-exporter` для установки systemd-сервиса с настраиваемыми bind-адресом, портом, режимом HTTP/HTTPS, путями кеша, интервалом сканирования и фильтрами сбора.
- Внутренние метрики экспортера: `oss_inventory_scan_success`, `oss_inventory_last_success_timestamp`, `oss_inventory_last_scan_duration_seconds`, `oss_inventory_rows_seen_total`, `oss_inventory_apps_seen_total` и `oss_inventory_scan_errors_total`.
- Документация на английском и русском языках, примеры playbook и PlantUML-диаграммы архитектуры.
