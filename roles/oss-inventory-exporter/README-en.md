# oss-inventory-exporter Ansible Role

## Purpose

`oss-inventory-exporter` installs and manages the `oss-inventory-exporter` Prometheus exporter as a systemd service on Linux hosts. The exporter periodically runs the local scanner, writes CSV/Prometheus/state caches, and serves metrics over HTTP or HTTPS.

The scanner needs root-equivalent read/search visibility for `/proc`, `/sys`, package metadata, process metadata, listener ownership, and Docker metadata. For that reason the service installed by this role runs as `root:root` by default, while the systemd unit applies a restrictive sandbox.

Runtime code is owned outside the role:

```text
oss_inventory_exporter/oss-inventory-exporter.py
oss_inventory_scanner/
```

The role copies runtime files, creates the cache directory, installs the systemd unit, and manages the service state. A normal role run without special tags always means install or update. Removal is available only through the `never,clean` tagged cleanup path.

## Installed Layout

```text
/opt/oss-inventory-exporter/
  oss-inventory-exporter.py
  oss_inventory_scanner/
    __init__.py
    oss_inventory.py
    prometheus.py

/var/lib/oss-inventory-exporter/
  oss-inventory.csv
  oss-inventory.prom
  state.json
```

The cache directory is owned by `root:root` and created with mode `0700`.

## Systemd Hardening

By default the unit uses:

- `User=root`, `Group=root`;
- `UMask=0077`;
- `CapabilityBoundingSet=CAP_DAC_READ_SEARCH`;
- `NoNewPrivileges=true`;
- `ProtectSystem=strict`;
- `ProtectHome=read-only`;
- `PrivateTmp=true`;
- `PrivateDevices=true`;
- kernel, cgroup, namespace, realtime, SUID/SGID, and personality restrictions;
- `ReadWritePaths={{ oss_inventory_exporter_cache_dir }}`.

`ProtectSystem=strict` makes the filesystem read-only for the service. The default writable path is the cache directory.

## Variables

All variables use the `oss_inventory_exporter_` prefix.

| Variable | Default | Description |
| --- | --- | --- |
| `oss_inventory_exporter_install_dir` | `/opt/oss-inventory-exporter` | Runtime install directory. |
| `oss_inventory_exporter_script_path` | `{{ oss_inventory_exporter_install_dir }}/oss-inventory-exporter.py` | Exporter script path. |
| `oss_inventory_exporter_cache_dir` | `/var/lib/oss-inventory-exporter` | Cache/state directory. |
| `oss_inventory_exporter_cache_dir_mode` | `0700` | Cache directory mode. |
| `oss_inventory_exporter_cache_csv_path` | `{{ oss_inventory_exporter_cache_dir }}/oss-inventory.csv` | CSV cache file. |
| `oss_inventory_exporter_cache_prom_path` | `{{ oss_inventory_exporter_cache_dir }}/oss-inventory.prom` | Prometheus text cache file. |
| `oss_inventory_exporter_state_json_path` | `{{ oss_inventory_exporter_cache_dir }}/state.json` | Current last-change state file. |
| `oss_inventory_exporter_python` | `/usr/bin/python3` | Python interpreter for the systemd unit. |
| `oss_inventory_exporter_service_name` | `oss-inventory-exporter` | systemd service name. |
| `oss_inventory_exporter_service_user` | `root` | Service user. Must be `root` for full scanner functionality. |
| `oss_inventory_exporter_service_group` | `root` | Service group. Must be `root` for full scanner functionality. |
| `oss_inventory_exporter_service_enabled` | `true` | Enable service at boot. |
| `oss_inventory_exporter_systemd_hardening` | `true` | Render systemd sandbox directives. |
| `oss_inventory_exporter_systemd_capability_bounding_set` | `[CAP_DAC_READ_SEARCH]` | systemd `CapabilityBoundingSet`. |
| `oss_inventory_exporter_systemd_read_write_paths` | `[{{ oss_inventory_exporter_cache_dir }}]` | Writable paths under `ProtectSystem=strict`. |
| `oss_inventory_exporter_bind_ip` | `0.0.0.0` | Exporter bind IP. |
| `oss_inventory_exporter_port` | `9118` | Exporter bind port. |
| `oss_inventory_exporter_scheme` | `http` | `http` or `https`. |
| `oss_inventory_exporter_tls_cert_file` | `""` | TLS certificate path on the target. |
| `oss_inventory_exporter_tls_key_file` | `""` | TLS private key path on the target. |
| `oss_inventory_exporter_tls_cert_src` | `""` | Inventory/control-node source certificate to copy. |
| `oss_inventory_exporter_tls_key_src` | `""` | Inventory/control-node source private key to copy. |
| `oss_inventory_exporter_tls_ca_src` | `[]` | CA source files to copy to the target. |
| `oss_inventory_exporter_tls_ca_dir` | `{{ oss_inventory_exporter_install_dir }}/tls/ca` | Target CA directory. |
| `oss_inventory_exporter_scan_interval` | `86400` | Scan interval in seconds. |
| `oss_inventory_exporter_metric_name` | `oss_version_and_port` | Full inventory metric name. |
| `oss_inventory_exporter_short_metric_name` | `oss_version` | Short inventory metric name. |
| `oss_inventory_exporter_skip_containers` | `false` | Do not report containerized apps. |
| `oss_inventory_exporter_skip_filesystem` | `false` | Disable filesystem binary discovery. |
| `oss_inventory_exporter_skip_port` | `false` | Do not collect listening ports. |
| `oss_inventory_exporter_scan_home` | `false` | Include `/home` paths in process/filesystem discovery. |
| `oss_inventory_exporter_is` | `nd` | `is`/`informsys` value. |
| `oss_inventory_exporter_env` | `nd` | `env` value. |
| `oss_inventory_exporter_group` | `nd` | `group` value. |
| `oss_inventory_exporter_nodename` | `{{ inventory_hostname }}` | `nodename` value. |
| `oss_inventory_exporter_software` | `[]` | Optional software filter. |
| `oss_inventory_exporter_log_level` | `INFO` | Python logging level. |
| `oss_inventory_exporter_extra_args` | `[]` | Extra exporter CLI arguments. |

## Tags

| Tag | Purpose |
| --- | --- |
| `oss-inventory-exporter` | Main role tasks. |
| `pre-req` | Validate settings and systemd availability. |
| `user` | Service account stage. |
| `install` | Create directories and install runtime files. |
| `ssl` | Copy and validate TLS certificate/key/CA files for HTTPS. |
| `config` | Install systemd unit and manage the service. |
| `clean` | Remove service, systemd unit, install directory, and cache directory via `--tags never,clean`. |

## Inventory Example

```ini
[oss_exporters]
srv1 ansible_host=192.0.2.21 ansible_user=ansible
srv2 ansible_host=192.0.2.22 ansible_user=ansible
```

## Playbook Example

```yaml
---
- name: Install OSS inventory exporter
  hosts: oss_exporters
  gather_facts: false

  vars:
    oss_inventory_exporter_port: 9118
    oss_inventory_exporter_scan_interval: 86400
    oss_inventory_exporter_env: prod
    oss_inventory_exporter_group: frontend
    oss_inventory_exporter_software:
      - nginx
      - openssh

  roles:
    - role: oss-inventory-exporter
```

## Molecule

The `molecule/default` scenario uses the Docker driver and a systemd container:

- `privileged: true`;
- `command: /usr/sbin/init`;
- `tmpfs` for `/run` and `/tmp`;
- `/sys/fs/cgroup` mount.

`converge.yml` installs the exporter on `127.0.0.1:19118` with a small scan set. `verify.yml` checks the service state, `/health`, `/metrics`, and cache directory mode `0700`.

Run:

```bash
cd roles/oss-inventory-exporter
molecule test
```

## Removal

Removal is not controlled by a state variable. To remove the exporter, run the playbook with the `never,clean` tags:

```bash
ansible-playbook playbook.yml --tags never,clean
```

The cleanup path stops and disables the service, removes the systemd unit, reloads systemd, removes the install directory, and removes the cache directory.
