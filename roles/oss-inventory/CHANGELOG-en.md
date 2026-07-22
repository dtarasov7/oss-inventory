# Changelog

## [1.2.0] - 2026-07-02

### Changed

- Restructured role tasks into `pre-req`, `user`, `install`, `ssl`, `config`, and `clean` files according to the project role template.
- Moved directory creation into `install.yml`; `user.yml` is kept for the user-management stage.
- Added English `README-en.md`; Russian role documentation is kept in `README.md`.
- Added explicit clean tag support with guarded output directory removal.
- Bundled scanner filesystem discovery now skips NAS/network filesystem mount points by default.
- Added Russian README, changelog, and diagram copies.

## [1.0.0] - 2026-07-02

### Added

- Separated `oss-inventory` as the Ansible CSV collection role.
- Documented that scanner code in `module_utils` is a vendored copy for Ansible transport.
- Kept `oss_csv_to_prom.py` as the role-owned CSV-to-Prometheus textfile converter.
- Added role changelog and role diagram.
