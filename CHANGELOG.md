# Changelog

## [1.2.0] - 2026-07-02

### Changed

- Removed Prometheus labels `new_instance` and `new_job` from inventory metrics.
- Renamed Prometheus label `new_env` to `env`.
- Renamed Prometheus label `informsys` to `is`; the CSV column remains `informsys`.
- Replaced retained change-event metrics with current last-change state metric `oss_inventory_last_change_timestamp`.
- Updated Grafana dashboards and documentation for the new labels.
- Added Russian `*-ru` copies for per-entity README, CHANGELOG, and PlantUML diagram files.

## [1.1.0] - 2026-07-02

### Changed

- Split the project into four explicit entities: scanner, CSV collection role, exporter runtime, and exporter installation role.
- Moved canonical scanner source to `oss_inventory_scanner/`.
- Moved exporter runtime source to `oss_inventory_exporter/`.
- Converted root README into a project map and added per-entity README, CHANGELOG, and diagrams.
- Updated `oss-inventory-exporter` role to install runtime from separated component directories.

### Added

- Tagged cleanup path `never,clean` for exporter role removal.
- Exporter stateful change tracking with `state.json`.
- Host-level metrics from the synthetic `opsys` row.
- Software and host fingerprints for Prometheus 2.5.x-compatible change detection.
- Current last-change timestamp metrics.
- Grafana v11+ dashboard JSON files for current inventory and change tracking.

## [1.0.0] - 2026-07-01

### Added

- OSS inventory collector for Linux hosts through CLI and Ansible module.
- Shared `oss_inventory` collection engine for packages, processes, ports, containers, filesystem scan, and host OS/resource rows.
- `oss_csv_to_prom.py` converter for CSV directories with `oss_version_and_port` and `oss_version` metrics.
- `oss-inventory-exporter.py` HTTP/HTTPS Prometheus exporter with startup and periodic scans, in-memory cache, disk CSV/Prometheus cache, and `/metrics`.
- `oss-inventory-exporter` Ansible role with systemd service installation and configurable bind address, port, HTTP/HTTPS mode, cache paths, scan interval, and scan filters.
- Exporter self-metrics: `oss_inventory_scan_success`, `oss_inventory_last_success_timestamp`, `oss_inventory_last_scan_duration_seconds`, `oss_inventory_rows_seen_total`, `oss_inventory_apps_seen_total`, and `oss_inventory_scan_errors_total`.
- English and Russian documentation, playbook examples, and PlantUML architecture diagrams.
