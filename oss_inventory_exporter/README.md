# oss-inventory-exporter

`oss-inventory-exporter` is a standalone HTTP/HTTPS Prometheus exporter that runs on a target server. It periodically calls `oss-inventory-scanner`, stores the latest successful result in memory and on disk, and exposes `/metrics`.

This component owns exporter runtime behavior. The Ansible role that installs it is a separate entity: `roles/oss-inventory-exporter`.

## Files

```text
oss_inventory_exporter/
  oss-inventory-exporter.py
  README.md
  CHANGELOG.md
  diagramms/
oss_inventory_scanner/
  __init__.py
  oss_inventory.py
  prometheus.py
```

Runtime layout after Ansible installation:

```text
/opt/oss-inventory-exporter/
  oss-inventory-exporter.py
  oss_inventory_scanner/
    __init__.py
    oss_inventory.py
    prometheus.py
```

## Manual Run

Prepare a temporary runtime directory:

```bash
mkdir -p /tmp/oss-inventory-exporter /tmp/oss-inventory-exporter-cache

cp oss_inventory_exporter/oss-inventory-exporter.py /tmp/oss-inventory-exporter/
cp -r oss_inventory_scanner /tmp/oss-inventory-exporter/
```

Run HTTP exporter mode:

```bash
python3 /tmp/oss-inventory-exporter/oss-inventory-exporter.py \
  --bind-ip 0.0.0.0 \
  --port 9118 \
  --scheme http \
  --scan-interval 86400 \
  --cache-csv /tmp/oss-inventory-exporter-cache/oss-inventory.csv \
  --cache-prom /tmp/oss-inventory-exporter-cache/oss-inventory.prom
```

Check metrics:

```bash
curl http://127.0.0.1:9118/metrics
```

Run one scan and exit:

```bash
python3 /tmp/oss-inventory-exporter/oss-inventory-exporter.py \
  --once \
  --cache-csv /tmp/oss-inventory-exporter-cache/oss-inventory.csv \
  --cache-prom /tmp/oss-inventory-exporter-cache/oss-inventory.prom
```

HTTPS mode:

```bash
python3 /tmp/oss-inventory-exporter/oss-inventory-exporter.py \
  --scheme https \
  --tls-cert-file /etc/oss-inventory-exporter/tls.crt \
  --tls-key-file /etc/oss-inventory-exporter/tls.key
```

## Metrics

Inventory metrics match the CSV converter format:

- `oss_version_and_port`
- `oss_version`

Base labels for the new exporter-owned metrics are `nodename`, `env`, `is`, and `group`. The CSV column `informsys` becomes Prometheus label `is`; synthetic labels `new_instance` and `new_job` are not emitted.

Exporter self-metrics:

- `oss_inventory_scan_success`
- `oss_inventory_last_success_timestamp`
- `oss_inventory_last_scan_duration_seconds`
- `oss_inventory_rows_seen_total`
- `oss_inventory_apps_seen_total`
- `oss_inventory_scan_errors_total`
- `oss_inventory_last_changes_tracked_total`

Change tracking metrics:

- `oss_inventory_software_fingerprint`
- `oss_inventory_host_fingerprint`
- `oss_inventory_host_info`
- `oss_inventory_host_cpu_cores`
- `oss_inventory_host_ram_mb`
- `oss_inventory_host_disk_gb`
- `oss_inventory_last_change_timestamp`

## Disk Cache

Current files:

```text
oss-inventory.csv
oss-inventory.prom
state.json
```

`state.json` stores the last normalized host/software snapshot and the current last-change records.

Change tracking CLI options:

```text
--state-json
```

The first run initializes `state.json` as a baseline and emits no last-change metrics.

Software fingerprint includes `appname`, `version`, and `binpath`; the synthetic `opsys` row is excluded and represented by separate host metrics.

## Change Tracking Flow

The exporter tracks changes itself; Prometheus only scrapes the resulting metrics.

On startup the exporter tries to load the existing `.prom` cache so `/metrics` can return the last successful inventory before the first new scan finishes. Then every scan does the same sequence:

1. Run `oss-inventory-scanner` locally and receive CSV lines.
2. Write `oss-inventory.csv`.
3. Render the regular inventory metrics `oss_version_and_port` and `oss_version` into `oss-inventory.prom`.
4. Parse the same CSV rows into a normalized runtime snapshot.
5. Load the previous `state.json`.
6. Compare previous and current snapshots and update current last-change records.
7. Atomically replace `state.json` with the current snapshot and last-change state.
8. Refresh in-memory metrics used by `/metrics`.

If a scan fails, the exporter keeps serving the previous successful cache. The self-metric `oss_inventory_scan_success` becomes `0`, and `oss_inventory_scan_errors_total` is incremented.

The first run with an empty `state.json` creates a baseline and does not emit `added` records. This prevents one initial scrape from producing a change record for every installed application.

## Software Change Identity

Software change tracking excludes the synthetic `appname="opsys"` row. Each software instance is identified by:

```text
(appname, binpath)
```

The software fingerprint is calculated from sorted tuples:

```text
appname, version, binpath
```

This means:

- a new `(appname, binpath)` updates `oss_inventory_last_change_timestamp` with `change_type="added"`, `previous_version="absent"`, and `current_version="<version>"`;
- a missing `(appname, binpath)` updates it with `change_type="removed"`, `previous_version="<version>"`, and `current_version="absent"`;
- the same `(appname, binpath)` with a different version updates it with `change_type="version_changed"`, `previous_version="<old>"`, and `current_version="<new>"`;
- a changed `binpath` is represented as `removed` for the old path and `added` for the new path.

`oss_inventory_last_change_timestamp` is not a history table. It stores the current last-change state for each tracked software identity. A later change for the same `(appname, binpath)` replaces the previous labels and timestamp in exporter output.

The exporter does not try to guess that two paths are a rename. That would be unsafe when a host has several instances of the same application.

## Host Change Identity

The scanner emits one synthetic `opsys` row. The exporter converts it into host-level fields instead of treating it as software:

| `opsys` source | Host field |
| --- | --- |
| CSV `os` | `os` |
| CSV `version` | `os_version` |
| CSV `binpath` | `cpu_cores` |
| CSV `port` | `ram_mb` |
| CSV `tls` | `disk_gb` |
| CSV `details` key `host_type` | `host_type` |
| CSV `details` key `virt` | `virt` |

The host fingerprint uses those fields. OS changes, CPU count changes, RAM changes, disk size changes, and virtualization/host-type changes update `oss_inventory_last_change_timestamp` with `change_scope="host"`, `change_type="host_changed"`, `field`, `previous_value`, and `current_value`.

## Dashboard Change Logic

`grafana/oss-inventory-changes.dashboard.json` is built on exporter-owned metrics, not on `changes(oss_version...)`. The regular inventory metrics use scan time as their value, so `changes(oss_version_and_port[...])` would detect every scan timestamp change instead of real inventory changes.

The dashboard uses:

```promql
changes(oss_inventory_software_fingerprint{env=~"$env",is=~"$is",nodename=~"$nodename"}[$__range]) > 0
```

to show servers where software set, version, or `binpath` changed.

It uses:

```promql
changes(oss_inventory_host_fingerprint{env=~"$env",is=~"$is",nodename=~"$nodename"}[$__range]) > 0
```

to show servers where host-level data from `opsys` changed.

Current last-change records are shown with an instant query:

```promql
oss_inventory_last_change_timestamp{env=~"$env",is=~"$is",nodename=~"$nodename"} * 1000
```

The metric value is the scan timestamp where the current last-change state was first observed. Labels carry the previous/current software version or host value. The dashboard also counts current records by `change_scope` and `change_type`:

```promql
count by (change_scope, change_type) (
  oss_inventory_last_change_timestamp{env=~"$env",is=~"$is",nodename=~"$nodename"}
)
```

Limitations:

- labels such as `previous_version`, `current_version`, `previous_value`, and `current_value` still create a new Prometheus series when the current last-change state changes;
- deleting `state.json` resets the baseline;
- old last-change labels can remain in Prometheus TSDB until Prometheus retention expires, but the exporter exposes only the current last-change state;
- changes are detected only after a successful scan and a Prometheus scrape.

## Diagrams

- `diagramms/01-exporter-runtime.puml`: startup, scan, cache, and scrape flow.
