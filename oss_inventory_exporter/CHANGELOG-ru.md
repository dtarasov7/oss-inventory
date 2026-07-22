# Журнал изменений

## [1.2.0] - 2026-07-02

### Изменено

- Метрики exporter теперь используют базовые labels `nodename`, `env`, `is` и `group`.
- Метрики инвентаризации больше не содержат синтетические labels `new_instance` и `new_job`.
- Change tracking отдает текущее last-change state через `oss_inventory_last_change_timestamp`.
- Удален fallback для старых labels state, которые не были внедрены.
- Добавлены русские копии README, changelog и диаграммы.

## [1.1.0] - 2026-07-02

### Добавлено

- Stateful change tracking с `state.json`.
- Метрики software и host fingerprint.
- Host-level метрики из синтетической строки `opsys`.
- Метрики текущего last-change state с timestamp обнаружения.
- Labels на внутренних метриках exporter для фильтрации в dashboards.

## [1.0.0] - 2026-07-02

### Добавлено

- Runtime `oss-inventory-exporter` отделен от Ansible-роли установки.
- Exporter импортирует канонический пакет `oss_inventory_scanner`.
- Добавлены README, changelog и runtime-диаграмма exporter.
