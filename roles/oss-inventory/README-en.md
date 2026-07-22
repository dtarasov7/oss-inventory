# oss-inventory Ansible Role

## Purpose

`oss-inventory` collects installed and running OSS software inventory from Linux hosts and stores one CSV file per host on the control node. It is intended for regular technical inventory of applications, runtimes, infrastructure services, and host environment data without changing target host state.

The role ships its own `collect_oss_version` Ansible module and vendored `module_utils` scanner code, so no global Ansible module installation is required.

The output file name is:

```text
<inventory_hostname>.csv
```

The output directory is controlled by `oss_inventory_output_dir`.

## Variables

All variables use the `oss_inventory_` prefix.

| Variable | Default | Description |
| --- | --- | --- |
| `oss_inventory_output_dir` | `{{ playbook_dir }}/output` | Directory on the control node where CSV files are saved. |
| `oss_inventory_skip_containers` | `false` | Do not collect containerized applications. |
| `oss_inventory_skip_filesystem` | `false` | Disable filesystem binary discovery. |
| `oss_inventory_skip_port` | `false` | Do not collect listening ports. |
| `oss_inventory_scan_home` | `false` | Include `/home` paths in process and filesystem discovery. |
| `oss_inventory_no_headers` | `false` | Do not include the CSV header line. |
| `oss_inventory_is` | `nd` | Value for the CSV `informsys` field. |
| `oss_inventory_env` | `nd` | Value for the CSV `env` field. |
| `oss_inventory_group` | `nd` | Value for the CSV `group` field. |
| `oss_inventory_software` | `[]` | Software filter. Empty list means the built-in default list. |
| `oss_inventory_clean_output_dir` | `false` | Remove `oss_inventory_output_dir` during explicit `--tags clean`. |

Filesystem discovery skips NAS/network mount points by default, including NFS, CIFS/SMB, SSHFS, CephFS, GlusterFS, S3FS, autofs-backed network trees, and paths returned by `locate`.

## Tags

| Tag | Purpose |
| --- | --- |
| `oss-inventory` | Main role tasks. |
| `pre-req` | Validate role settings and target facts. |
| `user` | User-management stage; this collection role creates no target users. |
| `install` | Create output directory and validate bundled module files. |
| `ssl` | No-op TLS stage; this role does not manage TLS. |
| `config` | Collect inventory and save CSV. |
| `clean` | Explicit cleanup via `--tags clean`. |
| `oss-inventory-output` | Create the CSV output directory on the control node. |
| `oss-inventory-collect` | Run inventory collection on the target host. |
| `oss-inventory-save` | Save the CSV file on the control node. |

## Inventory Example

```ini
[oss_hosts]
redos1 ansible_host=192.0.2.11 ansible_user=ansible
redos2 ansible_host=192.0.2.12 ansible_user=ansible
```

Local test inventory:

```ini
[oss_hosts]
localhost ansible_connection=local
```

## Playbook Example

```yaml
---
- name: Collect OSS inventory
  hosts: oss_hosts
  gather_facts: false

  vars:
    oss_inventory_output_dir: "{{ playbook_dir }}/output"
    oss_inventory_skip_port: false
    oss_inventory_skip_filesystem: false
    oss_inventory_is: billing
    oss_inventory_env: prod
    oss_inventory_group: frontend
    oss_inventory_software:
      - nginx
      - openssh
      - postgresql

  roles:
    - role: oss-inventory
```

## Molecule

The `molecule/default` scenario uses the Docker driver and a prebuilt image:

```yaml
image: molecule_local/redos:7.3.6
pre_build_image: true
```

`converge.yml` runs the role with a small scan set. `verify.yml` checks that the generated CSV exists, is non-empty, contains the expected header, host name, and `molecule/test/default` values.

Run:

```bash
cd roles/oss-inventory
molecule test
```

## CSV-to-Prometheus Converter

The `files/` directory contains:

```text
roles/oss-inventory/files/oss_csv_to_prom.py
roles/oss-inventory/files/README.md
```

It converts role-generated CSV files into Prometheus textfile metrics:

```bash
./oss_csv_to_prom.py /path/to/output --output /var/lib/node_exporter/textfile_collector/oss.prom
```
