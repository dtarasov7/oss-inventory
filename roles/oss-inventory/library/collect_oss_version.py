#!/usr/bin/python
# -*- coding: utf-8 -*-
"""Ansible module for OSS version inventory.

EN: Returns the same semicolon-separated rows as collect_oss_info.py.
RU: Возвращает те же строки с разделителем `;`, что и collect_oss_info.py.
"""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
---
module: collect_oss_version
short_description: Collect OSS software versions and runtime endpoints
description:
  - Collects installed and running OSS inventory from packages, processes, ports, containers, and filesystem scan.
  - Собирает инвентаризацию OSS из пакетов, процессов, портов, контейнеров и файловой системы.
  - Filesystem scan skips NAS/network filesystem mount points such as NFS and CIFS by default.
  - Сканирование файловой системы по умолчанию пропускает NAS/network mount points, например NFS и CIFS.
options:
  skip_containers:
    description:
      - Do not collect information about software running in containers.
      - Не получать информацию о программах, запущенных в контейнерах.
    type: bool
    default: false
  skip_filesystem:
    description:
      - Do not scan the filesystem.
      - Не сканировать файловую систему.
    type: bool
    default: false
  skip_port:
    description:
      - Do not collect listening ports.
      - Не получать информацию о прослушиваемых портах.
    type: bool
    default: false
  scan_home:
    description:
      - Include /home paths in process and filesystem discovery.
      - Сканировать пути в /home при анализе процессов и файловой системы.
    type: bool
    default: false
  is:
    description:
      - Value written to the output C(informsys) column.
      - Значение, которое записывается в выходную колонку C(informsys).
    type: str
    default: nd
  env:
    description:
      - Value written to the output C(env) column.
      - Значение, которое записывается в выходную колонку C(env).
    type: str
    default: nd
  group:
    description:
      - Value written to the output C(group) column.
      - Значение, которое записывается в выходную колонку C(group).
    type: str
    default: nd
  nodename:
    description:
      - Value written to the output C(nodename) column.
      - Значение, которое записывается в выходную колонку C(nodename).
    type: str
    default: nd
  no_headers:
    description:
      - Do not return the header line.
      - Не возвращать строку заголовка.
    type: bool
    default: false
  software:
    description:
      - OSS names to scan. When omitted, the default OSS list is used.
      - Список OSS для сканирования. Если не задан, используется список по умолчанию.
    type: list
    elements: str
author:
  - OSS inventory maintainers
"""

EXAMPLES = r"""
- name: Collect default OSS inventory
  collect_oss_version:

- name: Collect only nginx and keepalived without filesystem scan
  collect_oss_version:
    software:
      - nginx
      - keepalived
    skip_filesystem: true

- name: Collect Python tools from home virtual environments
  collect_oss_version:
    software:
      - python
      - pip
      - ansible
      - molecule
    scan_home: true

- name: Collect inventory with system and environment labels
  collect_oss_version:
    is: billing
    env: prod
    group: frontend
    nodename: "{{ inventory_hostname }}"
"""

RETURN = r"""
lines:
  description: Semicolon-separated inventory rows.
  returned: always
  type: list
  elements: str
scan_time:
  description: Scan timestamp in dd-mm-yyyy HH:MM format.
  returned: always
  type: str
stdout:
  description: Lines joined with newlines for convenient display.
  returned: always
  type: str
changed:
  description: Always false; the module is read-only.
  returned: always
  type: bool
"""

from ansible.module_utils.basic import AnsibleModule

try:
    from ansible.module_utils.oss_inventory import collect_inventory_lines, current_scan_time
except ImportError:
    from module_utils.oss_inventory import collect_inventory_lines, current_scan_time


def run_module():
    """Run the Ansible module. / Запустить Ansible-модуль.

    Returns:
        None. Exits through AnsibleModule.exit_json/fail_json. /
        None. Завершается через AnsibleModule.exit_json/fail_json.
    """

    module = AnsibleModule(
        argument_spec={
            "skip_containers": dict(type="bool", default=False),
            "skip_filesystem": dict(type="bool", default=False),
            "skip_port": dict(type="bool", default=False),
            "scan_home": dict(type="bool", default=False),
            "is": dict(type="str", default="nd"),
            "env": dict(type="str", default="nd"),
            "group": dict(type="str", default="nd"),
            "nodename": dict(type="str", default="nd"),
            "no_headers": dict(type="bool", default=False),
            "software": dict(type="list", elements="str", required=False),
        },
        supports_check_mode=True,
    )

    scan_time = current_scan_time()
    try:
        lines = collect_inventory_lines(
            software=module.params.get("software"),
            no_headers=module.params["no_headers"],
            skip_containers=module.params["skip_containers"],
            skip_filesystem=module.params["skip_filesystem"],
            skip_port=module.params["skip_port"],
            scan_home=module.params["scan_home"],
            scan_time=scan_time,
            inventory_is=module.params["is"],
            env=module.params["env"],
            group=module.params["group"],
            nodename=module.params["nodename"],
        )
    except Exception as exc:
        module.fail_json(msg=str(exc), changed=False)

    module.exit_json(
        changed=False,
        lines=lines,
        stdout="\n".join(lines),
        scan_time=scan_time,
    )


def main():
    """Module entrypoint. / Точка входа модуля.

    Returns:
        None. / None.
    """

    run_module()


if __name__ == "__main__":
    main()
