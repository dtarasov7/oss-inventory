# Ansible-роль oss-inventory-exporter

## Назначение

`oss-inventory-exporter` устанавливает и управляет systemd-сервисом Prometheus exporter на целевых Linux-хостах. Exporter периодически запускает локальный scanner, пишет CSV/Prometheus/state cache и отдает метрики через HTTP или HTTPS.

Для полного набора данных scanner-у нужен root-equivalent read/search access к `/proc`, `/sys`, package metadata, process metadata, listener ownership и Docker metadata. Поэтому сервис, установленный этой ролью, по умолчанию запускается от `root:root`, но systemd unit ограничивает его права sandbox-настройками.

Runtime-код находится вне роли:

```text
oss_inventory_exporter/oss-inventory-exporter.py
oss_inventory_scanner/
```

Роль только копирует runtime-файлы, создает cache directory, устанавливает systemd unit и управляет сервисом. Обычный запуск роли без специальных тегов всегда означает установку или обновление. Удаление выполняется только через tagged cleanup path `never,clean`.

## Layout после установки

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

Cache directory создается с режимом `0700`, владелец `root:root`.

## Systemd hardening

По умолчанию unit запускается с:

- `User=root`, `Group=root`;
- `UMask=0077`;
- `CapabilityBoundingSet=CAP_DAC_READ_SEARCH`;
- `NoNewPrivileges=true`;
- `ProtectSystem=strict`;
- `ProtectHome=read-only`;
- `PrivateTmp=true`;
- `PrivateDevices=true`;
- `ProtectKernelTunables=true`;
- `ProtectKernelModules=true`;
- `ProtectKernelLogs=true`;
- `ProtectControlGroups=true`;
- `RestrictSUIDSGID=true`;
- `RestrictNamespaces=true`;
- `LockPersonality=true`;
- `MemoryDenyWriteExecute=true`;
- `SystemCallArchitectures=native`;
- `RestrictRealtime=true`;
- `ReadWritePaths={{ oss_inventory_exporter_cache_dir }}`.

`ProtectSystem=strict` делает filesystem read-only для сервиса. Единственное место записи по умолчанию - cache directory, добавленный в `ReadWritePaths`.

## Переменные

Все переменные роли начинаются с `oss_inventory_exporter_`.

| Переменная | Значение по умолчанию | Описание |
| --- | --- | --- |
| `oss_inventory_exporter_install_dir` | `/opt/oss-inventory-exporter` | Каталог установки runtime-файлов. |
| `oss_inventory_exporter_script_path` | `{{ oss_inventory_exporter_install_dir }}/oss-inventory-exporter.py` | Путь к exporter script. |
| `oss_inventory_exporter_cache_dir` | `/var/lib/oss-inventory-exporter` | Каталог cache/state. |
| `oss_inventory_exporter_cache_dir_mode` | `0700` | Режим cache directory. |
| `oss_inventory_exporter_cache_csv_path` | `{{ oss_inventory_exporter_cache_dir }}/oss-inventory.csv` | CSV cache file. |
| `oss_inventory_exporter_cache_prom_path` | `{{ oss_inventory_exporter_cache_dir }}/oss-inventory.prom` | Prometheus text cache file. |
| `oss_inventory_exporter_state_json_path` | `{{ oss_inventory_exporter_cache_dir }}/state.json` | State file для current last-change records. |
| `oss_inventory_exporter_python` | `/usr/bin/python3` | Python interpreter для systemd unit. |
| `oss_inventory_exporter_service_name` | `oss-inventory-exporter` | Имя systemd service. |
| `oss_inventory_exporter_service_user` | `root` | Пользователь сервиса. Для полного функционала должен быть `root`. |
| `oss_inventory_exporter_service_group` | `root` | Группа сервиса. Для полного функционала должна быть `root`. |
| `oss_inventory_exporter_service_enabled` | `true` | Включать service при boot. |
| `oss_inventory_exporter_systemd_hardening` | `true` | Включать sandbox/hardening directives в unit. |
| `oss_inventory_exporter_systemd_capability_bounding_set` | `[CAP_DAC_READ_SEARCH]` | CapabilityBoundingSet для service. |
| `oss_inventory_exporter_systemd_read_write_paths` | `[{{ oss_inventory_exporter_cache_dir }}]` | Пути записи при `ProtectSystem=strict`. |
| `oss_inventory_exporter_bind_ip` | `0.0.0.0` | Bind IP exporter-а. |
| `oss_inventory_exporter_port` | `9118` | Bind port exporter-а. |
| `oss_inventory_exporter_scheme` | `http` | `http` или `https`. |
| `oss_inventory_exporter_tls_cert_file` | `""` | TLS certificate file для HTTPS. |
| `oss_inventory_exporter_tls_key_file` | `""` | TLS private key file для HTTPS. |
| `oss_inventory_exporter_tls_cert_src` | `""` | Source path сертификата в inventory/control node для копирования на target. |
| `oss_inventory_exporter_tls_key_src` | `""` | Source path private key в inventory/control node для копирования на target. |
| `oss_inventory_exporter_tls_ca_src` | `[]` | Список source paths root/intermediate CA для копирования на target. |
| `oss_inventory_exporter_tls_ca_dir` | `{{ oss_inventory_exporter_install_dir }}/tls/ca` | Каталог CA files на target. |
| `oss_inventory_exporter_scan_interval` | `86400` | Интервал scan в секундах. |
| `oss_inventory_exporter_metric_name` | `oss_version_and_port` | Полная inventory metric. |
| `oss_inventory_exporter_short_metric_name` | `oss_version` | Краткая inventory metric. |
| `oss_inventory_exporter_skip_containers` | `false` | Не выводить containerized apps. |
| `oss_inventory_exporter_skip_filesystem` | `false` | Отключить filesystem binary discovery. |
| `oss_inventory_exporter_skip_port` | `false` | Не собирать listening ports. |
| `oss_inventory_exporter_scan_home` | `false` | Включить `/home` paths в process/filesystem discovery. |
| `oss_inventory_exporter_is` | `nd` | Значение label/CSV поля `is`/`informsys`. |
| `oss_inventory_exporter_env` | `nd` | Значение label/CSV поля `env`. |
| `oss_inventory_exporter_group` | `nd` | Значение label/CSV поля `group`. |
| `oss_inventory_exporter_nodename` | `{{ inventory_hostname }}` | Значение label/CSV поля `nodename`. |
| `oss_inventory_exporter_software` | `[]` | Optional software filter. |
| `oss_inventory_exporter_log_level` | `INFO` | Python logging level. |
| `oss_inventory_exporter_extra_args` | `[]` | Дополнительные CLI arguments exporter-а. |

## Теги

| Тег | Что выполняет |
| --- | --- |
| `oss-inventory-exporter` | Основные задачи роли. |
| `pre-req` | Проверка параметров и systemd availability. |
| `user` | Проверка/описание service account. |
| `install` | Создание directories и копирование exporter/scanner runtime. |
| `ssl` | Копирование и проверка TLS certificate/key/CA при HTTPS. |
| `config` | Установка systemd unit и управление сервисом. |
| `clean` | Удаление service, systemd unit, install directory и cache directory через `--tags never,clean`. |

## Пример inventory

```ini
[oss_exporters]
srv1 ansible_host=192.0.2.21 ansible_user=ansible
srv2 ansible_host=192.0.2.22 ansible_user=ansible
```

## Пример playbook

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

Сценарий `molecule/default` использует Docker driver и systemd container:

- `privileged: true`;
- `command: /usr/sbin/init`;
- `tmpfs` для `/run` и `/tmp`;
- mount `/sys/fs/cgroup`.

`converge.yml` устанавливает exporter на `127.0.0.1:19118` с ограниченным scan-набором. `verify.yml` проверяет, что service active, `/health` отвечает, `/metrics` содержит inventory/self metrics, а cache directory имеет mode `0700`.

Запуск:

```bash
cd roles/oss-inventory-exporter
molecule test
```

## Удаление

Удаление не управляется переменной состояния. Чтобы удалить exporter, запустите playbook с тегами `never,clean`:

```bash
ansible-playbook playbook.yml --tags never,clean
```

Cleanup path останавливает и отключает service, удаляет systemd unit, перезагружает systemd, удаляет install directory и cache directory.

## Диаграммы

- `diagramms/01-role-flow.puml`: flow установки/обновления и tagged cleanup.
- `diagramms/01-role-flow-ru.puml`: русская версия диаграммы.
