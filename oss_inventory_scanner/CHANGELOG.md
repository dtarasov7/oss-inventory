# Changelog

## [1.2.0] - 2026-07-02

### Changed

- Prometheus rendering helpers now emit `env` and `is` labels instead of `new_env` and `informsys`.
- Removed synthetic `new_instance` and `new_job` labels from rendered inventory metrics.
- Filesystem discovery now skips NAS/network filesystem mount points by default.
- Added Russian README, changelog, and diagram copies.

## [1.0.0] - 2026-07-02

### Added

- Separated `oss-inventory-scanner` as the canonical local scanner component.
- Added scanner README, changelog, and component diagram.
- Kept Ansible role module_utils as a vendored copy for Ansible module transport.
