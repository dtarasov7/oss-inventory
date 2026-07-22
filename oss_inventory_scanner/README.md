# oss-inventory-scanner

`oss-inventory-scanner` is the local Python scanner that inspects a Linux host and returns OSS inventory rows in semicolon-separated CSV format.

This component owns the collection logic. It does not install services, does not run Ansible tasks, and does not expose HTTP metrics by itself.

## Files

```text
oss_inventory_scanner/
  __init__.py
  oss_inventory.py
  prometheus.py
  README.md
  CHANGELOG.md
  diagramms/
collect_oss_info.py
collect_oss_info.sh
```

`oss_inventory.py` is the canonical scanner implementation for local CLI and exporter usage.

`prometheus.py` contains Prometheus rendering helpers reused by the exporter runtime. The historical CSV converter in `roles/oss-inventory/files/oss_csv_to_prom.py` remains role-owned because it is shipped with the CSV-producing Ansible role.

The Ansible module in `roles/oss-inventory/library/collect_oss_version.py` still uses `roles/oss-inventory/module_utils/oss_inventory.py` as a vendored copy for Ansible module transport. Keep that copy synchronized with `oss_inventory_scanner/oss_inventory.py` when scanner logic changes.

## CLI

Run the default scan:

```bash
./collect_oss_info.py
```

Scan selected software:

```bash
./collect_oss_info.py --software nginx,openssh,postgresql
```

Common flags:

- `--skip-port`
- `--no-filesystem-scan`
- `--skip-containers`
- `--scan-home`
- `--is`
- `--env`
- `--group`
- `--nodename`

## Output

```text
nodename;os;appname;version;binpath;informsys;env;group;bindip;port;tls;run;details;scandate
```

The synthetic `opsys` row represents host-level data:

- `version`: OS/release;
- `binpath`: CPU count;
- `port`: RAM size with `MB`;
- `tls`: disk size with `GB`;
- `details`: host type and virtualization details.

## Collection Workflow

The scanner builds one in-memory inventory and enriches it from several sources. Later sources can add runtime details to software first found by earlier sources.

1. Build the software selection.

   If `--software` is not set, the scanner uses the built-in default OSS list. Names are canonicalized, for example `postgres` becomes `postgresql`, `httpd` becomes `apache`, and selected `python`/`pip` expand to versioned runtime names.

2. Collect package-manager data.

   The scanner uses the first supported package manager available on the host:

   - `dpkg-query`;
   - `rpm`;
   - `apk`;
   - `pacman`.

   Package records provide installed software and package versions. Auxiliary packages such as libraries, headers, locale packages, clients, docs, and plugins are filtered out unless they represent an actual tracked runtime or CLI. The scanner tries to resolve the main binary path from package file lists.

3. Collect running processes.

   Processes are read from `/proc`. If `/proc` metadata is incomplete, the scanner adds a fallback pass through `ps auxww`. It skips its own process, known helper processes, container processes, container filesystem paths, and `/home` binaries unless `--scan-home` is enabled.

   For a process owned by a package, the scanner uses package ownership and package version. For unmanaged processes, it infers software from the executable path or command name and probes the executable with known safe version flags.

4. Collect listening ports.

   Unless `--skip-port` is set, the scanner reads listeners from `ss -H -ltnup`. If `ss` is unavailable or returns no data, it falls back to `/proc/net/tcp`, `/proc/net/tcp6`, `/proc/net/udp`, and `/proc/net/udp6`, then maps socket inodes back to PIDs through `/proc/<pid>/fd`.

   TCP listeners are probed locally to classify the connection as `tls`, `mtls`, `plain`, or `unknown`. UDP listeners are reported as `unknown`.

5. Handle Docker published ports.

   A `docker-proxy` process is not reported as software by itself. When container scanning is enabled, the scanner parses the proxy arguments, finds the target container through `docker inspect`, derives software/version from the container image, and emits a row such as `container:docker:<name>`. `--skip-containers` disables this reporting.

6. Run filesystem discovery.

   Unless `--no-filesystem-scan` is set, the scanner searches for unmanaged executable binaries. It combines `locate` results with a bounded walk of `/usr/bin`, `/usr/sbin`, `/usr/local/bin`, `/usr/local/sbin`, `/opt`, and `/srv`. `/home` is included only with `--scan-home`. NAS/network filesystem mount points such as NFS, CIFS/SMB, SSHFS, CephFS, GlusterFS, S3FS, autofs-backed network trees, and similar filesystems are skipped by default.

   Package-owned files are skipped because they were already handled by package-manager collection. Unmanaged binaries are version-probed and marked with `details=source=filesystem`.

7. Add the synthetic `opsys` row.

   The scanner prepends one host-level row with `appname=opsys`. It contains OS/release, logical CPU count, RAM, total block-device capacity, and virtual/physical host details. Exporter change tracking treats this row as host data, not as OSS software.

## De-duplication

The scanner tracks installed instances, running instances, and listener rows separately, then merges them into sorted output rows.

The main instance identity is:

```text
software, version, binary_path
```

Listener rows also include `bindip`, `port`, and `tls`. Package-only rows with the same software/version/path as a listener row are suppressed. Non-service tools such as `python`, `pip`, `openssl`, `kubectl`, and similar CLI/runtime entries use `run=na` instead of `yes` or `no`.

## Limits and Assumptions

- The scanner is Linux-oriented and depends on `/proc`, `/sys`, and common Linux package managers.
- Version detection is best-effort. If package metadata and known version commands fail, version becomes `unknown`.
- TLS detection is best-effort and local. Firewalls, bind addresses, protocol-specific handshakes, or client-certificate requirements can result in `unknown`, `plain`, or `mtls`.
- Filesystem discovery only checks known roots and executable filenames from the selected/default software list.
- `locate` can be stale; direct filesystem walking is used as a second source.
- `/home` paths are skipped by default to avoid reporting user-local tools and virtual environments. Use `--scan-home` to include them.
- NAS/network filesystem mount points are skipped by default during filesystem discovery, including paths returned by `locate`.
- Container detection focuses on host-visible processes and Docker published ports. It does not perform full Kubernetes or CRI inventory.
- Disk size is the sum of non-loop block devices from `/sys/block`; logical volumes, mounts, and quotas are not modeled separately.
- The scanner does not persist state and does not detect changes by itself. Change tracking is owned by `oss-inventory-exporter`.

## Diagrams

- `diagramms/01-scanner-pipeline.puml`: scanner collection pipeline.
