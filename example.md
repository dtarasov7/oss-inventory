# Example: Single nginx Instance Change Tracking

This example shows what the exporter exposes when one host has only one OSS application.

Assumptions:

- host: `srv1`;
- labels: `env="prod"`, `is="app"`, `group="web"`;
- application: `nginx`;
- binary path: `/usr/sbin/nginx`;
- scan interval: once per day;
- 4 May is an already initialized baseline;
- timestamps are shown symbolically as `<scan_ts_N_may>`.

Timeline:

- 4 May: nginx `1.20.0` is installed.
- 5 May: nginx is upgraded to `1.30.2`.
- 7 May: nginx is removed.
- 9 May: nginx `1.31.1` is installed.

## 4 May

Current inventory:

```text
oss_version_and_port{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  appname="nginx",
  version="1.20.0",
  binpath="/usr/sbin/nginx",
  ...
} <scan_ts_4_may>
```

Last-change metric:

```text
# No oss_inventory_last_change_timestamp for nginx.
# 4 May is the baseline, not a detected change.
```

## 5 May

Current inventory:

```text
oss_version_and_port{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  appname="nginx",
  version="1.30.2",
  binpath="/usr/sbin/nginx",
  ...
} <scan_ts_5_may>
```

Current last-change state:

```text
oss_inventory_last_change_timestamp{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  change_scope="software",
  change_type="version_changed",
  appname="nginx",
  binpath="/usr/sbin/nginx",
  previous_version="1.20.0",
  current_version="1.30.2"
} <scan_ts_5_may>
```

## 6 May

Current inventory:

```text
oss_version_and_port{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  appname="nginx",
  version="1.30.2",
  binpath="/usr/sbin/nginx",
  ...
} <scan_ts_6_may>
```

Current last-change state stays the same:

```text
oss_inventory_last_change_timestamp{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  change_scope="software",
  change_type="version_changed",
  appname="nginx",
  binpath="/usr/sbin/nginx",
  previous_version="1.20.0",
  current_version="1.30.2"
} <scan_ts_5_may>
```

## 7 May

Current inventory:

```text
# No oss_version_and_port{appname="nginx", ...}.
```

Current last-change state:

```text
oss_inventory_last_change_timestamp{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  change_scope="software",
  change_type="removed",
  appname="nginx",
  binpath="/usr/sbin/nginx",
  previous_version="1.30.2",
  current_version="absent"
} <scan_ts_7_may>
```

## 8 May

Current inventory:

```text
# No oss_version_and_port{appname="nginx", ...}.
```

Current last-change state stays the same:

```text
oss_inventory_last_change_timestamp{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  change_scope="software",
  change_type="removed",
  appname="nginx",
  binpath="/usr/sbin/nginx",
  previous_version="1.30.2",
  current_version="absent"
} <scan_ts_7_may>
```

## 9 May

Current inventory:

```text
oss_version_and_port{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  appname="nginx",
  version="1.31.1",
  binpath="/usr/sbin/nginx",
  ...
} <scan_ts_9_may>
```

Current last-change state:

```text
oss_inventory_last_change_timestamp{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  change_scope="software",
  change_type="added",
  appname="nginx",
  binpath="/usr/sbin/nginx",
  previous_version="absent",
  current_version="1.31.1"
} <scan_ts_9_may>
```

## 10 May

Current inventory:

```text
oss_version_and_port{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  appname="nginx",
  version="1.31.1",
  binpath="/usr/sbin/nginx",
  ...
} <scan_ts_10_may>
```

Current last-change state stays the same:

```text
oss_inventory_last_change_timestamp{
  nodename="srv1",
  env="prod",
  is="app",
  group="web",
  change_scope="software",
  change_type="added",
  appname="nginx",
  binpath="/usr/sbin/nginx",
  previous_version="absent",
  current_version="1.31.1"
} <scan_ts_9_may>
```

## Important Behavior

On 10 May the exporter no longer exposes the 5 May version change as current last-change state for nginx. It exposes only the latest current previous/current state for `(appname="nginx", binpath="/usr/sbin/nginx")`.

