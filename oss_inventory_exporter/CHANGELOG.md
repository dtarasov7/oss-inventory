# Changelog

## [1.2.0] - 2026-07-02

### Changed

- Exporter-owned metrics now use base labels `nodename`, `env`, `is`, and `group`.
- Inventory metrics no longer include synthetic `new_instance` and `new_job` labels.
- Change tracking exposes current last-change state through `oss_inventory_last_change_timestamp`.
- Removed backward-compatible state label fallback for labels that were never deployed.
- Added Russian README, changelog, and diagram copies.

## [1.1.0] - 2026-07-02

### Added

- Stateful change tracking with `state.json`.
- Software and host fingerprint metrics.
- Host-level metrics from the synthetic `opsys` row.
- Current last-change timestamp metrics.
- Labels on exporter self-metrics for dashboard filtering.

## [1.0.0] - 2026-07-02

### Added

- Separated `oss-inventory-exporter` runtime from the Ansible installation role.
- Exporter imports the canonical `oss_inventory_scanner` package.
- Added exporter README, changelog, and runtime diagram.
