# Grafana Dashboards

Dashboards target Grafana v11+ and Prometheus 2.5.x+.

## Files

- `oss-inventory-table.dashboard.json`: current OSS inventory table.
- `oss-inventory-changes.dashboard.json`: OSS software, version, binpath, and host-level change view.

## Variables

Both dashboards use:

- `datasource`: Prometheus datasource.
- `env`: multi-value, label `env`.
- `is`: multi-value, label `is`.
- `nodename`: multi-value, label `nodename`.

## Prometheus Compatibility

Queries intentionally use PromQL compatible with Prometheus 2.5.x+:

- ordinary label selectors;
- `changes()`;
- `count by (...)`;
- `time()`;
- no `@` modifier;
- no subqueries;
- no `last_over_time` / `present_over_time`.

## Required Metrics

The table dashboard can use existing inventory metrics:

- `oss_version_and_port`
- `oss_version`

The changes dashboard requires `oss-inventory-exporter` v1.2.0+ metrics:

- `oss_inventory_software_fingerprint`
- `oss_inventory_host_fingerprint`
- `oss_inventory_host_info`
- `oss_inventory_host_cpu_cores`
- `oss_inventory_host_ram_mb`
- `oss_inventory_host_disk_gb`
- `oss_inventory_last_change_timestamp`
- `oss_inventory_last_changes_tracked_total`

## Dashboard Logic

`oss-inventory-table.dashboard.json` is a current-state dashboard. It uses instant Prometheus queries against `oss_version_and_port`:

- `appname!="opsys"` for the main software table;
- `appname="opsys"` for the host row table.

The metric value is the scan timestamp. The dashboard multiplies it by `1000` so Grafana can render it as a datetime column.

`oss-inventory-changes.dashboard.json` is a change dashboard. It does not run `changes()` on `oss_version` or `oss_version_and_port`, because those metric values are scan timestamps and would change on every successful scan.

The dashboard has these logical blocks:

| Panel | Query purpose |
| --- | --- |
| Servers With OSS Changes | `changes(oss_inventory_software_fingerprint[$__range]) > 0` finds hosts where software composition, version, or `binpath` changed. |
| Servers With Host Changes | `changes(oss_inventory_host_fingerprint[$__range]) > 0` finds hosts where OS/resources/virtualization data from `opsys` changed. |
| Current Last Changes | Shows current `oss_inventory_last_change_timestamp` records with previous/current software versions or host values. |
| Current Last Changes By Type | Counts current last-change records by `change_scope` and `change_type`. |
| Exporter Last Success Age | Shows freshness from `time() - oss_inventory_last_success_timestamp`. |

All dashboard filters use regex matchers such as `env=~"$env"` so multi-value variables and `All` work correctly.

The last-change table is not a history table. It shows the current previous/current state stored by the exporter. Fingerprint panels still use Prometheus range data to show whether Prometheus observed a fingerprint change inside the selected time range.
