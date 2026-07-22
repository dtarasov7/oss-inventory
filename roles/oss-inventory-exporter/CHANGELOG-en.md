# Changelog

## [1.2.0] - 2026-07-02

### Changed

- Exporter service installed by the role now runs as `root:root` for full scanner visibility, with cache directory mode `0700`.
- Added systemd hardening defaults with `CAP_DAC_READ_SEARCH`, `ProtectSystem=strict`, and an explicit cache `ReadWritePaths` entry.
- TLS stage can now copy certificate, private key, and CA files specified from inventory/control node sources.
- Restructured role tasks into `pre-req`, `user`, `install`, `ssl`, `config`, and `clean` files according to the project role template.
- Added English `README-en.md`; Russian role documentation is kept in `README.md`.
- Added Molecule default scenario for the exporter systemd service.
- Documented exporter label changes used by the installed runtime metrics.
- Updated service arguments and role variables for the current `state.json` based change-tracking model.
- Added Russian README, changelog, and diagram copies.
- Removed state-variable install/removal control; a normal run now always installs or updates, and removal is available only through the `never,clean` tags.

## [1.1.0] - 2026-07-02

### Added

- Role variables and systemd arguments for exporter `state.json`.

## [1.0.0] - 2026-07-02

### Added

- Separated `oss-inventory-exporter` Ansible role from exporter runtime code.
- Role installs runtime from `oss_inventory_exporter/` and scanner package from `oss_inventory_scanner/`.
- Added a tagged cleanup path for removing the service and runtime files.
- Added role changelog and installation flow diagram.
