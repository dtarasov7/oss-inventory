# OSS Inventory

[![Версия](https://img.shields.io/badge/version-1.2.0-blue.svg)](CHANGELOG-ru.md)

Репозиторий разделен на четыре явные сущности. При изменениях кода и документации их ответственности нужно держать раздельно.

## Сущности

| Сущность | Путь | Ответственность |
| --- | --- | --- |
| `oss-inventory-scanner` | `oss_inventory_scanner/` | Локальный Python scanner. Собирает данные по OSS и host-level данным, возвращает CSV-строки. |
| роль `oss-inventory` | `roles/oss-inventory/` | Запускает scanner на целевых серверах через Ansible и сохраняет CSV на Ansible control node. Содержит CSV-to-Prometheus textfile converter. |
| `oss-inventory-exporter` | `oss_inventory_exporter/` | Самостоятельный HTTP/HTTPS Prometheus exporter. Периодически запускает scanner на локальном host и отдает `/metrics`. |
| роль `oss-inventory-exporter` | `roles/oss-inventory-exporter/` | Устанавливает, настраивает, запускает и в дальнейшем должна удалять exporter service на целевых серверах. |
| Grafana dashboards | `grafana/` | Дашборды Grafana v11+ для текущей инвентаризации и tracking изменений. |

## Документация компонентов

- [oss-inventory-scanner](oss_inventory_scanner/README-ru.md)
- [Ansible-роль oss-inventory](roles/oss-inventory/README.md)
- [oss-inventory-exporter](oss_inventory_exporter/README-ru.md)
- [Ansible-роль oss-inventory-exporter](roles/oss-inventory-exporter/README.md)
- [Grafana dashboards](grafana/README-ru.md)

Runtime-компоненты имеют локализованные README/changelog файлы. Ansible-роли используют `README.md` и `CHANGELOG.md` для русской документации, а `README-en.md` и `CHANGELOG-en.md` для английской документации.

## Краткий поток данных

`oss-inventory-scanner` выполняет локальную best-effort инвентаризацию Linux. Он сначала собирает package-manager records, затем обогащает их данными running processes, добавляет listening ports, опционально ищет unmanaged binaries на диске и добавляет в начало синтетическую host-строку `appname="opsys"`. Подробный порядок scanner-а и ограничения описаны в [oss_inventory_scanner/README-ru.md](oss_inventory_scanner/README-ru.md).

`oss-inventory-exporter` периодически запускает scanner, записывает CSV и Prometheus caches, сравнивает текущий нормализованный snapshot с `state.json`, хранит текущие last-change records в этом state file и отдает через `/metrics` как текущую инвентаризацию, так и change-tracking metrics. Подробная логика state и fingerprints описана в [oss_inventory_exporter/README-ru.md](oss_inventory_exporter/README-ru.md).

Grafana dashboards используют эти metrics: dashboard таблицы показывает текущее состояние, а dashboard изменений использует fingerprints и текущие last-change records exporter-а вместо `changes()` по metrics со scan timestamp. Логика panels описана в [grafana/README-ru.md](grafana/README-ru.md).

Пример отслеживания nginx по дням находится в [example-ru.md](example-ru.md).

## Текущие границы кода

`oss_inventory_scanner/oss_inventory.py` - каноническая реализация scanner-а для локального CLI и runtime exporter-а.

Ansible-модулю все еще нужна role-local vendored copy в `roles/oss-inventory/module_utils/oss_inventory.py`, потому что Ansible упаковывает `module_utils` вместе с custom module при запуске на target host. При изменении scanner logic эту копию нужно синхронизировать.

Runtime exporter-а находится в `oss_inventory_exporter/oss-inventory-exporter.py`. Роль установки копирует его оттуда и дополнительно устанавливает пакет scanner-а в каталог установки exporter-а.

## Быстрый старт

Локальный запуск scanner-а:

```bash
./collect_oss_info.py
```

Сбор CSV через Ansible:

```bash
ansible-playbook -i localhost, -c local playbook_oss-inventory_role.yml
```

Установка exporter-а через Ansible:

```bash
ansible-playbook -i localhost, -c local playbook_oss-inventory-exporter_role.yml
```

Ручной запуск exporter-а:

```bash
mkdir -p /tmp/oss-inventory-exporter /tmp/oss-inventory-exporter-cache
cp oss_inventory_exporter/oss-inventory-exporter.py /tmp/oss-inventory-exporter/
cp -r oss_inventory_scanner /tmp/oss-inventory-exporter/

python3 /tmp/oss-inventory-exporter/oss-inventory-exporter.py \
  --bind-ip 0.0.0.0 \
  --port 9118 \
  --scheme http \
  --scan-interval 86400 \
  --cache-csv /tmp/oss-inventory-exporter-cache/oss-inventory.csv \
  --cache-prom /tmp/oss-inventory-exporter-cache/oss-inventory.prom
```

## Диаграммы уровня проекта

Общие диаграммы проекта остаются в `diagramms/`:

- `01-system-context-ru.puml`
- `03-collection-pipeline-ru.puml`
- `04-internal-data-model-ru.puml`
- `05-prometheus-export-ru.puml`
- `06-exporter-runtime-ru.puml`

Диаграммы отдельных сущностей лежат рядом с каждой сущностью.

## Заметки по реализации

Актуальные заметки по Prometheus-only tracking изменений находятся в [hadoff.md](hadoff.md).

## Author

**Tarasov Dmitry**
- Email: dtarasov7@gmail.com

## Attribution

Parts of this code were generated with assistance.
