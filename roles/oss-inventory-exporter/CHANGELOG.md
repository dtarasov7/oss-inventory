# Журнал изменений

## [1.2.0] - 2026-07-02

### Изменено

- Service exporter-а, устанавливаемый ролью, теперь запускается как `root:root` для полной видимости scanner-а, cache directory создается с mode `0700`.
- Добавлены default systemd hardening настройки с `CAP_DAC_READ_SEARCH`, `ProtectSystem=strict` и явным `ReadWritePaths` для cache directory.
- TLS stage теперь может копировать certificate, private key и CA files, заданные в inventory/control node.
- Tasks роли разнесены на `pre-req`, `user`, `install`, `ssl`, `config` и `clean` по project role template.
- Добавлен английский `README-en.md`, а русская документация роли закреплена в `README.md`.
- Добавлен Molecule default scenario для systemd service exporter-а.
- Документированы изменения labels, которые использует установленный runtime exporter.
- Обновлены аргументы service и переменные роли под текущую модель change tracking на базе `state.json`.
- Добавлены русские копии README, changelog и диаграммы.
- Удалено управление установкой/удалением через переменную состояния; обычный запуск теперь всегда install/update, удаление выполняется только через теги `never,clean`.

## [1.1.0] - 2026-07-02

### Добавлено

- Переменные роли и аргументы systemd для `state.json`.

## [1.0.0] - 2026-07-02

### Добавлено

- Ansible-роль `oss-inventory-exporter` отделена от runtime-кода exporter.
- Роль устанавливает runtime из `oss_inventory_exporter/` и пакет scanner из `oss_inventory_scanner/`.
- Добавлен tagged cleanup path для удаления сервиса и runtime-файлов.
- Добавлены changelog роли и диаграмма flow установки.
