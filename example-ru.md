# Пример: отслеживание изменений одного nginx

Этот пример показывает, что exporter отдает, когда на host есть только одно OSS-приложение.

Допущения:

- host: `srv1`;
- labels: `env="prod"`, `is="app"`, `group="web"`;
- приложение: `nginx`;
- binary path: `/usr/sbin/nginx`;
- scan interval: один раз в сутки;
- 4 мая уже является инициализированным baseline;
- timestamps показаны символически как `<scan_ts_N_may>`.

Timeline:

- 4 мая: установлен nginx `1.20.0`.
- 5 мая: nginx обновлен до `1.30.2`.
- 7 мая: nginx удален.
- 9 мая: установлен nginx `1.31.1`.

## 4 мая

Текущая инвентаризация:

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
# Для nginx нет oss_inventory_last_change_timestamp.
# 4 мая является baseline, а не обнаруженным изменением.
```

## 5 мая

Текущая инвентаризация:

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

Текущее last-change state:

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

## 6 мая

Текущая инвентаризация:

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

Текущее last-change state не меняется:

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

## 7 мая

Текущая инвентаризация:

```text
# Нет oss_version_and_port{appname="nginx", ...}.
```

Текущее last-change state:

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

## 8 мая

Текущая инвентаризация:

```text
# Нет oss_version_and_port{appname="nginx", ...}.
```

Текущее last-change state не меняется:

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

## 9 мая

Текущая инвентаризация:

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

Текущее last-change state:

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

## 10 мая

Текущая инвентаризация:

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

Текущее last-change state не меняется:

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

## Важное поведение

10 мая exporter уже не отдает изменение версии от 5 мая как текущее last-change state для nginx. Он отдает только последнее текущее previous/current состояние для `(appname="nginx", binpath="/usr/sbin/nginx")`.

