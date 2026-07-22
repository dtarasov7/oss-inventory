# OSS Inventory

[![Version](https://img.shields.io/badge/version-1.2.0-blue.svg)](CHANGELOG.md)

This repository is split into four explicit entities. Keep their responsibilities separate when changing code or documentation.

## Entities

| Entity | Path | Responsibility |
| --- | --- | --- |
| `oss-inventory-scanner` | `oss_inventory_scanner/` | Local Python scanner. Collects OSS and host data and returns CSV rows. |
| `oss-inventory` role | `roles/oss-inventory/` | Runs the scanner on target hosts through Ansible and saves CSV files on the Ansible control node. Includes the CSV-to-Prometheus textfile converter. |
| `oss-inventory-exporter` | `oss_inventory_exporter/` | Standalone HTTP/HTTPS Prometheus exporter. Periodically runs the scanner on the local host and serves `/metrics`. |
| `oss-inventory-exporter` role | `roles/oss-inventory-exporter/` | Installs, configures, starts, and later should remove the exporter service on target hosts. |
| Grafana dashboards | `grafana/` | Grafana v11+ dashboards for current inventory and change tracking. |

## Component Documentation

- [oss-inventory-scanner](oss_inventory_scanner/README.md)
- [oss-inventory Ansible role](roles/oss-inventory/README-en.md)
- [oss-inventory-exporter](oss_inventory_exporter/README.md)
- [oss-inventory-exporter Ansible role](roles/oss-inventory-exporter/README-en.md)
- [Grafana dashboards](grafana/README.md)

Runtime components have their own localized README/changelog files. Ansible roles use `README.md` and `CHANGELOG.md` for Russian documentation, plus `README-en.md` and `CHANGELOG-en.md` for English documentation.

## Data Flow Summary

`oss-inventory-scanner` performs a local best-effort Linux inventory. It collects package-manager records first, enriches them with running process data, attaches listening ports, optionally discovers unmanaged binaries on disk, and prepends the synthetic `appname="opsys"` host row. The detailed scanner sequence and limits are documented in [oss_inventory_scanner/README.md](oss_inventory_scanner/README.md).

`oss-inventory-exporter` periodically runs the scanner, writes CSV and Prometheus caches, compares the current normalized snapshot with `state.json`, stores current last-change records in that state file, and exposes both current inventory and change-tracking metrics from `/metrics`. The detailed state and fingerprint logic is documented in [oss_inventory_exporter/README.md](oss_inventory_exporter/README.md).

Grafana dashboards consume those metrics: the table dashboard shows current inventory, while the changes dashboard uses exporter-owned fingerprints and current last-change records rather than running `changes()` on scan timestamp metrics. Panel logic is documented in [grafana/README.md](grafana/README.md).

See [eample.md](eample.md) for a day-by-day nginx change tracking example.

## Current Code Boundaries

`oss_inventory_scanner/oss_inventory.py` is the canonical scanner implementation for local CLI and exporter runtime usage.

The Ansible module still needs a role-local vendored copy at `roles/oss-inventory/module_utils/oss_inventory.py`, because Ansible packages `module_utils` with the custom module when executing on target hosts. Keep it synchronized when scanner logic changes.

The exporter runtime lives in `oss_inventory_exporter/oss-inventory-exporter.py`. The installer role copies it from there and also installs the scanner package under the exporter install directory.

## Quick Start

Run the scanner locally:

```bash
./collect_oss_info.py
```

Collect CSV through Ansible:

```bash
ansible-playbook -i localhost, -c local playbook_oss-inventory_role.yml
```

Install exporter through Ansible:

```bash
ansible-playbook -i localhost, -c local playbook_oss-inventory-exporter_role.yml
```

Run exporter manually:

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

## Project-Level Diagrams

Project-level diagrams remain in `diagramms/`:

- `01-system-context.puml`
- `03-collection-pipeline.puml`
- `04-internal-data-model.puml`
- `05-prometheus-export.puml`
- `06-exporter-runtime.puml`

Entity-specific diagrams live next to each entity.

## Implementation Notes

Current Prometheus-only change-tracking notes are in [hadoff.md](hadoff.md).

## Author

**Tarasov Dmitry**
- Email: dtarasov7@gmail.com

## Attribution

Parts of this code were generated with assistance.
