# Журнал изменений

## [1.2.0] - 2026-07-02

### Изменено

- Tasks роли разнесены на `pre-req`, `user`, `install`, `ssl`, `config` и `clean` по project role template.
- Каталоги перенесены в `install.yml`, а `user.yml` оставлен только для user-management stage по обновленному template.
- Добавлен английский `README-en.md`, а русская документация роли закреплена в `README.md`.
- Добавлена явная поддержка tag `clean` с защищенным удалением output directory.
- Встроенный scanner filesystem discovery теперь по умолчанию пропускает NAS/network filesystem mount points.
- Добавлены русские копии README, changelog и диаграммы.

## [1.0.0] - 2026-07-02

### Добавлено

- `oss-inventory` выделена как Ansible-роль сбора CSV.
- Документировано, что код сканера в `module_utils` является vendored copy для транспорта Ansible.
- `oss_csv_to_prom.py` сохранен как принадлежащий роли CSV-to-Prometheus textfile converter.
- Добавлены changelog роли и диаграмма роли.
