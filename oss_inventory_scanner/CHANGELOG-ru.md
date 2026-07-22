# Журнал изменений

## [1.2.0] - 2026-07-02

### Изменено

- Helpers формирования Prometheus теперь отдают labels `env` и `is` вместо `new_env` и `informsys`.
- Из метрик инвентаризации удалены синтетические labels `new_instance` и `new_job`.
- Filesystem discovery теперь по умолчанию пропускает NAS/network filesystem mount points.
- Добавлены русские копии README, changelog и диаграммы.

## [1.0.0] - 2026-07-02

### Добавлено

- `oss-inventory-scanner` выделен как канонический локальный компонент сканирования.
- Добавлены README, changelog и компонентная диаграмма сканера.
- Для транспорта Ansible-модуля сохранена vendored copy в `module_utils`.
