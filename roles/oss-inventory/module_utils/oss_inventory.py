#!/usr/bin/env python3
"""Collect OSS inventory from packages, processes, listeners, and files.

EN: Emits semicolon-separated rows for installed and running OSS instances.
RU: Выводит строки с разделителем `;` для установленных и запущенных OSS.

EN: The collection order is packages, processes, listening ports, filesystem
fallback, and finally the synthetic `opsys` host row.
RU: Порядок сбора: пакеты, процессы, слушающие порты, filesystem fallback,
затем синтетическая host-строка `opsys`.
"""

import argparse
from datetime import datetime
import json
import os
import re
import shlex
import shutil
import socket
import ssl
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple


DEFAULT_SOFTWARE = [
    # Web servers, proxies, and application runtimes.
    "nginx", "openresty", "angie", "apache2", "httpd", "lighttpd", "caddy", "traefik",
    "haproxy", "envoy", "varnish", "squid", "tomcat", "jetty", "wildfly", "jboss",
    "keycloak", "eureka", "casdoor",

    # Databases, queues, caches, and storage.
    "postgresql", "postgres", "psql", "patroni", "pgbouncer", "mysql", "mariadb",
    "redis", "mongodb", "mongod", "rabbitmq", "kafka", "zookeeper", "clickhouse",
    "cassandra", "influxdb", "memcached", "tarantool", "minio", "greenplum",
    "hadoop", "debezium", "graphite",

    # Search, observability, and telemetry.
    "elasticsearch", "opensearch", "opensearch-dashboards", "data-prepper", "logstash",
    "kibana", "prometheus", "grafana", "alertmanager", "victoria-metrics",
    "victoriametrics", "vmagent", "vmalert", "vmalertmanager", "vmauth", "vminsert",
    "vmselect", "vmstorage", "vmbackup", "vmrestore", "vmctl", "jaeger", "otelcol",
    "loki", "vector", "fluentbit", "telegraf", "telegraph", "node-exporter",
    "blackbox-exporter", "blackbox_exporter", "exporter-exporter", "rabbit-exporter",
    "process-exporter", "elasticsearch-exporter", "karma", "promxy",

    # Service discovery, secrets, networking, and infrastructure.
    "consul", "vault", "etcd", "mosquitto", "emqx", "nats", "docker", "containerd",
    "podman", "kubelet", "kubeadm", "kubectl", "crictl", "systemd", "named", "bind",
    "unbound", "powerdns", "postfix", "dovecot", "openssh", "sshd", "vsftpd",
    "proftpd", "pure-ftpd", "samba", "rsync", "openvpn", "wireguard", "coturn",
    "chronyd", "keepalived", "corosync",

    # DevOps, repositories, CI, and code quality.
    "jenkins", "gitlab", "gitlab-runner", "gitea", "nexus", "artifactory",
    "sonarqube", "ansible", "ansible-playbook", "molecule", "codex", "claude-code",
    "claude",

    # Languages, runtimes, libraries, and OS components.
    "java", "openjdk", "nodejs", "node", "npm", "yarn", "python", "python2",
    "python3", "pip", "pip2", "pip3", "openssl", "glibc", "kernel",

    # IDEs, editors, AI/local model tools, and browsers.
    "vscode", "code", "code-insiders", "code-server", "vscode-server", "pycharm",
    "ollama", "llama", "lamma", "google-chrome", "chromium", "firefox",
    "yandex-browser", "opera", "brave-browser", "vivaldi", "microsoft-edge",

    # Security and endpoint protection.
    "zabbix-agentd", "zabbix_agentd", "zabbix-agent2", "zabbix_agent2", "wazuh",
    "fail2ban", "crowdsec", "kaspersky", "kesl", "kav4fs", "klnagent",

    # Ceph components.
    "ceph", "ceph-mon", "ceph-mgr", "ceph-osd", "ceph-mds", "ceph-radosgw",
    "radosgw", "ceph-volume", "ceph-common", "ceph-fuse", "cephfs-mirror",
    "ceph-exporter",
]

BINARY_TO_SOFTWARE = {
    "apache2": "apache",
    "httpd": "apache",
    "dockerd": "docker-ce",
    "sshd": "openssh",
    "postgres": "postgresql",
    "postmaster": "postgresql",
    "mysqld": "mysql",
    "mariadbd": "mysql",
    "mongod": "mongodb",
    "redis-server": "redis",
    "named": "bind",
    "pdns_server": "powerdns",
    "ceph-radosgw": "radosgw",
    "radosgw": "radosgw",
    "victoriametrics": "victoria-metrics",
    "fluent-bit": "fluentbit",
    "node_exporter": "node-exporter",
    "blackbox_exporter": "blackbox-exporter",
    "exporter_exporter": "exporter-exporter",
    "rabbitmq_exporter": "rabbit-exporter",
    "rabbit_exporter": "rabbit-exporter",
    "process_exporter": "process-exporter",
    "jaeger-agent": "jaeger-agent",
    "jaeger-collector": "jaeger-collector",
    "jaeger-query": "jaeger-query",
    "jaeger-ingester": "jaeger-ingester",
    "jaeger-all-in-one": "jaeger-all-in-one",
    "otelcol-contrib": "otelcol",
    "otelcol-custom": "otelcol",
    "chrony": "chronyd",
    "java": "java",
    "javac": "java",
    "node": "nodejs",
    "nodejs": "nodejs",
    "npm": "npm",
    "yarn": "yarn",
    "ansible": "ansible",
    "ansible-playbook": "ansible",
    "ansible-galaxy": "ansible",
    "ansible-vault": "ansible",
    "ansible-inventory": "ansible",
    "ansible-doc": "ansible",
    "molecule": "molecule",
    "code": "vscode",
    "code-insiders": "vscode",
    "code-server": "vscode-server",
    "vscode-server": "vscode-server",
    "pycharm": "pycharm",
    "pycharm.sh": "pycharm",
    "ollama": "ollama",
    "llama": "llama",
    "lamma": "llama",
    "llama-cli": "llama",
    "llama-server": "llama",
    "google-chrome": "google-chrome",
    "google-chrome-stable": "google-chrome",
    "chrome": "google-chrome",
    "chromium": "chromium",
    "chromium-browser": "chromium",
    "firefox": "firefox",
    "firefox-esr": "firefox",
    "yandex-browser": "yandex-browser",
    "yandex-browser-stable": "yandex-browser",
    "opera": "opera",
    "opera-stable": "opera",
    "brave-browser": "brave-browser",
    "vivaldi": "vivaldi",
    "vivaldi-stable": "vivaldi",
    "microsoft-edge": "microsoft-edge",
    "microsoft-edge-stable": "microsoft-edge",
    "elasticsearch_exporter": "elasticsearch-exporter",
    "prometheus-elasticsearch-exporter": "elasticsearch-exporter",
    "kesl-control": "kaspersky",
    "kesl": "kaspersky",
    "kav4fs": "kaspersky",
    "klnagent": "kaspersky",
    "kaspersky": "kaspersky",
    "fail2ban-client": "fail2ban",
    "fail2ban-server": "fail2ban",
    "crowdsec-firewall-bouncer": "crowdsec-firewall-bouncer",
    "cscli": "crowdsec",
    "zabbix_agentd": "zabbix-agentd",
    "zabbix_agent2": "zabbix-agent2",
    "telegraf": "telegraf",
    "telegraph": "telegraf",
    "wazuh-agentd": "wazuh",
    "wazuh-manager": "wazuh",
    "wazuh-analysisd": "wazuh",
    "wazuh-execd": "wazuh",
    "wazuh-logcollector": "wazuh",
}

VERSION_COMMANDS = {
    "nginx": [["-v"], ["-V"]],
    "openresty": [["-v"], ["-V"]],
    "angie": [["-v"], ["-V"]],
    "apache": [["-v"]],
    "openssl": [["version"]],
    "python": [["--version"], ["-V"]],
    "python2": [["--version"], ["-V"]],
    "python3": [["--version"], ["-V"]],
    "pip": [["--version"], ["-V"]],
    "pip2": [["--version"], ["-V"]],
    "pip3": [["--version"], ["-V"]],
    "consul": [["version"], ["--version"]],
    "keycloak": [["--version"], ["version"]],
    "ceph": [["--version"], ["-v"]],
    "radosgw": [["--version"], ["-v"]],
    "opensearch": [["--version"], ["-V"]],
    "opensearch-dashboards": [["--version"]],
    "kibana": [["--version"]],
    "victoria-metrics": [["--version"], ["-version"]],
    "vmagent": [["--version"], ["-version"]],
    "vmalert": [["--version"], ["-version"]],
    "vmalertmanager": [["--version"], ["-version"]],
    "vmauth": [["--version"], ["-version"]],
    "vminsert": [["--version"], ["-version"]],
    "vmselect": [["--version"], ["-version"]],
    "vmstorage": [["--version"], ["-version"]],
    "vmbackup": [["--version"], ["-version"]],
    "vmrestore": [["--version"], ["-version"]],
    "vmctl": [["--version"], ["-version"]],
    "data-prepper": [["--version"], ["version"]],
    "jaeger": [["version"], ["--version"]],
    "jaeger-agent": [["version"], ["--version"]],
    "jaeger-collector": [["version"], ["--version"]],
    "jaeger-query": [["version"], ["--version"]],
    "jaeger-ingester": [["version"], ["--version"]],
    "jaeger-all-in-one": [["version"], ["--version"]],
    "otelcol": [["--version"], ["version"]],
    "kubeadm": [["version", "-o", "short"], ["version"]],
    "kubectl": [["version", "--client=true", "--short=true"], ["version", "--client=true"]],
    "crictl": [["--version"], ["version"]],
    "chronyd": [["-v"], ["--version"]],
    "gitlab-runner": [["--version"], ["-v"]],
    "vector": [["--version"], ["-V"]],
    "loki": [["--version"], ["-version"]],
    "logstash": [["--version"], ["-V"]],
    "fluentbit": [["--version"], ["-V"]],
    "node-exporter": [["--version"], ["-version"]],
    "blackbox-exporter": [["--version"], ["-version"]],
    "exporter-exporter": [["--version"], ["-version"]],
    "rabbit-exporter": [["--version"], ["-version"]],
    "process-exporter": [["--version"], ["-version"]],
    "eureka": [["--version"], ["version"]],
    "tomcat": [["version"], ["--version"]],
    "casdoor": [["--version"], ["version"]],
    "systemd": [["--version"]],
    "elasticsearch-exporter": [["--version"], ["-version"]],
    "kaspersky": [["--version"], ["-v"], ["--app-info"]],
    "keepalived": [["--version"], ["-v"]],
    "psql": [["--version"], ["-V"]],
    "fail2ban": [["--version"], ["-V"]],
    "crowdsec": [["--version"], ["version"]],
    "crowdsec-firewall-bouncer": [["--version"], ["version"]],
    "java": [["--version"], ["-version"]],
    "nodejs": [["--version"], ["-v"]],
    "npm": [["--version"], ["-v"]],
    "yarn": [["--version"], ["-v"]],
    "ansible": [["--version"], ["version"]],
    "molecule": [["--version"], ["version"]],
    "vscode": [["--version"], ["-v"]],
    "vscode-server": [["--version"], ["-v"]],
    "pycharm": [["--version"], ["-v"]],
    "ollama": [["--version"], ["-v"]],
    "llama": [["--version"], ["--help"]],
    "google-chrome": [["--version"]],
    "chromium": [["--version"]],
    "firefox": [["--version"], ["-v"]],
    "yandex-browser": [["--version"]],
    "opera": [["--version"]],
    "brave-browser": [["--version"]],
    "vivaldi": [["--version"]],
    "microsoft-edge": [["--version"]],
    "codex": [["--version"], ["version"]],
    "claude-code": [["--version"], ["version"]],
    "karma": [["--version"], ["version"]],
    "promxy": [["--version"], ["version"]],
    "corosync": [["--version"], ["-v"]],
    "debezium": [["--version"], ["version"]],
    "graphite": [["--version"], ["version"]],
    "greenplum": [["--version"], ["version"]],
    "hadoop": [["version"], ["--version"]],
    "patroni": [["--version"], ["version"]],
    "pgbouncer": [["--version"], ["-V"]],
    "tarantool": [["--version"], ["-v"]],
    "zabbix-agentd": [["--version"], ["-V"]],
    "zabbix-agent2": [["--version"], ["-V"]],
    "wildfly": [["--version"], ["version"]],
    "wazuh": [["--version"], ["-v"]],
    "telegraf": [["--version"], ["version"]],
}

SCAN_ROOTS = ["/usr/bin", "/usr/sbin", "/usr/local/bin", "/usr/local/sbin", "/opt", "/srv"]
CONTAINER_MARKERS = ("containerd", "kubelet", "overlay")
NETWORK_FILESYSTEM_TYPES = {
    "9p",
    "afs",
    "autofs",
    "beegfs",
    "ceph",
    "ceph-fuse",
    "cifs",
    "coda",
    "davfs",
    "fuse.ceph",
    "fuse.davfs",
    "fuse.gcsfuse",
    "fuse.glusterfs",
    "fuse.goofys",
    "fuse.juicefs",
    "fuse.rclone",
    "fuse.s3fs",
    "fuse.sshfs",
    "gcsfuse",
    "glusterfs",
    "goofys",
    "juicefs",
    "lustre",
    "nfs",
    "nfs4",
    "panfs",
    "rclone",
    "s3fs",
    "smb3",
    "smbfs",
    "sshfs",
}
NON_SERVICE_SOFTWARE = {
    "python", "python2", "python3", "pip", "pip2", "pip3", "glibc",
    "openssl", "kernel", "psql", "kubectl", "kubeadm", "crictl",
    "ceph-volume", "vmctl", "cscli", "docker-compose",
    "docker-compose-switch", "rsync", "java", "nodejs", "npm", "yarn",
    "ansible", "molecule", "codex", "claude-code",
}
IGNORED_PROCESS_BASENAMES = {
    "containerd-shim",
    "containerd-shim-runc-v1",
    "containerd-shim-runc-v2",
    "docker-proxy",
    "sftp-server",
    "udevadm",
    "systemd-userwork",
}


@dataclass(frozen=True)
class Row:
    """Inventory output row. / Строка итогового отчета.

    Args:
        software: Canonical OSS name. / Каноническое имя ПО.
        version: Upstream version plus variant suffixes. / Версия ПО с суффиксами режима.
        binary_path: Binary path or container pseudo-path. / Путь к бинарнику или container-псевдопуть.
        bind_ip: IP address where the port listens. / IP-адрес, на котором слушается порт.
        port: Listening host port, if any. / Прослушиваемый порт хоста, если есть.
        connection_type: plain/tls/mtls/unknown. / Тип соединения plain/tls/mtls/unknown.
        running: yes/no/na. / Признак запуска yes/no/na.
        details: Extra source/runtime metadata. / Дополнительные сведения об источнике.
    """

    software: str
    version: str
    binary_path: str
    bind_ip: str
    port: str
    connection_type: str
    running: str
    details: str = ""


@dataclass
class ProcessInfo:
    """Normalized process metadata. / Нормализованные данные процесса.

    Args:
        pid: Process ID. / PID процесса.
        exe: Resolved executable path. / Разрешенный путь к исполняемому файлу.
        comm: Short process name. / Краткое имя процесса.
        cmdline: Full command line. / Полная командная строка.
    """

    pid: int
    exe: str
    comm: str
    cmdline: str


class Inventory:
    """Mutable inventory state and de-duplication rules. / Состояние инвентаризации и дедупликация.

    Args:
        selected: User-selected software filters. / Фильтры ПО от пользователя.

    Notes:
        EN: State is split into installed instances, running instances, and
        explicit listener rows. Output merges those views by software, version,
        and binary path to avoid duplicate package/process/listener records.
        RU: Состояние разделено на установленные экземпляры, запущенные
        экземпляры и строки listener-ов. Вывод объединяет эти представления по
        ПО, версии и пути к бинарнику, чтобы избежать дублей пакет/процесс/listener.
    """

    def __init__(self, selected: Sequence[str]) -> None:
        selected_set = {item.lower() for item in selected} | {canonical_software_name(item).lower() for item in selected}
        if "python" in selected_set:
            selected_set.update({"python2", "python3"})
        if "pip" in selected_set:
            selected_set.update({"pip2", "pip3"})
        self.selected = sorted(selected_set)
        self.installed: Dict[Tuple[str, str, str], str] = {}
        self.package_softwares: Set[str] = set()
        self.running: Dict[Tuple[str, str, str], str] = {}
        self.rows: Set[Row] = set()

    def add_installed(self, software: str, version: str, binary_path: str = "", details: str = "") -> None:
        """Add an installed instance. / Добавить установленный экземпляр.

        Args:
            software: Raw or canonical software name. / Исходное или каноническое имя ПО.
            version: Raw package or probed version. / Версия из пакета или пробника.
            binary_path: Main executable path, if known. / Основной бинарник, если известен.
            details: Optional source metadata. / Дополнительные сведения об источнике.

        Returns:
            None. Silently skips uninteresting or auxiliary packages. /
            None. Неподходящие и служебные пакеты молча пропускаются.
        """

        software = canonical_software_name(software)
        version = normalize_version(version) or "unknown"
        binary_path = normalize_path(binary_path)
        if not self.should_collect_software(software):
            return
        key = (software, version, binary_path)
        self.installed.setdefault(key, details)
        self.package_softwares.add(software)

    def add_unmanaged(self, software: str, version: str, binary_path: str, details: str) -> None:
        """Add a non-package-managed instance. / Добавить экземпляр вне пакетного менеджера.

        Args:
            software: Raw or canonical software name. / Исходное или каноническое имя ПО.
            version: Version from executable probe. / Версия из запуска бинарника.
            binary_path: Executable path. / Путь к исполняемому файлу.
            details: Source metadata. / Сведения об источнике.

        Returns:
            None. Duplicate instance keys are ignored. /
            None. Дубли по ключу экземпляра игнорируются.
        """

        software = canonical_software_name(software)
        version = normalize_version(version) or "unknown"
        binary_path = normalize_path(binary_path)
        if not self.is_interesting(software):
            return
        if (software, version, binary_path) in self.installed:
            return
        if software in self.package_softwares and version == "unknown":
            return
        self.installed.setdefault((software, version, binary_path), details)

    def mark_running(self, software: str, version: str, binary_path: str = "", details: str = "") -> None:
        """Mark an instance as running. / Пометить экземпляр как запущенный.

        Args:
            software: Software name. / Имя ПО.
            version: Software version. / Версия ПО.
            binary_path: Executable path. / Путь к бинарнику.
            details: Optional runtime metadata. / Дополнительные сведения о запуске.

        Returns:
            None. Unknown software outside the filter is ignored. /
            None. ПО вне фильтра игнорируется.
        """

        software = canonical_software_name(software)
        version = normalize_version(version) or "unknown"
        binary_path = normalize_path(binary_path)
        if not self.is_interesting(software):
            return
        self.running.setdefault((software, version, binary_path), details)

    def add_listener(self, software: str, version: str, binary_path: str, bind_ip: str, port: str, conn: str, details: str = "") -> None:
        """Add a listening instance row. / Добавить строку слушающего экземпляра.

        Args:
            software: Software name. / Имя ПО.
            version: Software version. / Версия ПО.
            binary_path: Executable or container path. / Путь к бинарнику или контейнеру.
            bind_ip: Listener bind IP. / IP-адрес прослушивания.
            port: Host listening port. / Порт на хосте.
            conn: Connection type. / Тип соединения.
            details: Optional runtime details. / Дополнительные сведения.

        Returns:
            None. Also marks the same instance as running. /
            None. Также помечает этот экземпляр как запущенный.
        """

        software = canonical_software_name(software)
        version = normalize_version(version) or "unknown"
        binary_path = normalize_path(binary_path)
        if not self.is_interesting(software):
            return
        self.rows.add(Row(software, version, binary_path, bind_ip or "unknown", port, conn, "na" if is_non_service_software(software) else "yes", details))
        self.mark_running(software, version, binary_path, details)

    def is_interesting(self, software: str) -> bool:
        """Check the user/default software filter. / Проверить фильтр ПО.

        Args:
            software: Canonical software name. / Каноническое имя ПО.

        Returns:
            True when the software should be reported. / True, если ПО нужно выводить.
        """

        name = software.lower()
        for item in self.selected:
            if name == item or name.startswith(item + "-"):
                return True
        return False

    def should_collect_software(self, software: str) -> bool:
        """Check filter plus auxiliary-package suppression. / Проверить фильтр и отсечь служебные пакеты.

        Args:
            software: Software name. / Имя ПО.

        Returns:
            True when package records should be collected. /
            True, если записи пакета нужно собирать.
        """

        software = canonical_software_name(software)
        return self.is_interesting(software) and not is_auxiliary_package(software)

    def output_rows(self) -> List[Row]:
        """Build sorted output rows from collected state. / Собрать отсортированные строки отчета.

        Returns:
            Sorted rows with installed-only and listening instances merged. /
            Отсортированные строки с объединением установленных и слушающих экземпляров.

        Notes:
            EN: Instance identity includes software, version, and binary_path.
            RU: Идентичность экземпляра включает ПО, версию и путь к бинарнику.
        """

        rows = set(self.rows)
        for (software, version, binary_path), details in self.installed.items():
            if software == "python" and any(key[0] in ("python2", "python3") and key[1] == version for key in self.installed):
                continue
            if not binary_path and any(
                key[0] == software and key[1] == version and key[2]
                for key in self.installed
            ):
                continue
            if any(
                row.software == software
                and (row.version == version or row.version.startswith(version + "-"))
                and row.binary_path == binary_path
                for row in rows
            ):
                continue
            running_version = next(
                (
                    running_key[1]
                    for running_key in self.running
                    if running_key[0] == software
                    and running_key[1].startswith(version + "-")
                    and running_key[2] == binary_path
                ),
                "",
            )
            if running_version:
                continue
            running_key = (software, version, binary_path)
            running_details = self.running.get(running_key, "")
            running = "na" if is_non_service_software(software) else "yes" if running_key in self.running else "no"
            rows.add(Row(software, version, binary_path, "na", "na", "na", running, running_details or details))
        return sorted(rows, key=lambda row: (row.software, version_sort_key(row.version), row.binary_path, row.bind_ip, port_sort_key(row.port), row.connection_type, row.details))


def run_command(argv: Sequence[str], timeout: int = 5, env: Optional[Dict[str, str]] = None) -> str:
    """Run a command and return combined output. / Запустить команду и вернуть общий вывод.

    Args:
        argv: Command and arguments. / Команда и аргументы.
        timeout: Maximum runtime in seconds. / Максимальное время выполнения в секундах.
        env: Extra environment values. / Дополнительные переменные окружения.

    Returns:
        stdout + stderr text, or an empty string on OS errors/timeouts. /
        Текст stdout + stderr либо пустая строка при ошибке ОС или таймауте.
    """

    run_env = None
    if env:
        run_env = os.environ.copy()
        run_env.update(env)
    try:
        proc = subprocess.run(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            check=False,
            env=run_env,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (proc.stdout or "") + (proc.stderr or "")


def command_exists(name: str) -> bool:
    """Check whether a command is available in PATH. / Проверить наличие команды в PATH.

    Args:
        name: Command name. / Имя команды.

    Returns:
        True when the command can be resolved. / True, если команда найдена.
    """

    return shutil.which(name) is not None


def normalize_path(path: str) -> str:
    """Normalize filesystem paths while preserving pseudo-paths. / Нормализовать путь, сохраняя псевдопути.

    Args:
        path: Filesystem path or pseudo-path such as container:docker:name. /
            Файловый путь или псевдопуть вида container:docker:name.

    Returns:
        realpath for filesystem paths, unchanged pseudo-paths, or empty string. /
        realpath для файловых путей, неизмененный псевдопуть или пустая строка.
    """

    if not path:
        return ""
    if re.match(r"^[A-Za-z0-9_.-]+:", path):
        return path
    try:
        return os.path.realpath(path)
    except OSError:
        return path


def sanitize(value: object) -> str:
    """Prepare a value for semicolon-separated output. / Подготовить значение для вывода через `;`.

    Args:
        value: Any printable value. / Любое печатаемое значение.

    Returns:
        String without newlines or semicolons. / Строка без переводов строк и `;`.
    """

    text = "" if value is None else str(value)
    return text.replace("\n", " ").replace("\r", " ").replace(";", ",")


def emit(row: Row) -> None:
    """Print one output row. / Напечатать одну строку отчета.

    Args:
        row: Inventory row. / Строка инвентаризации.

    Returns:
        None. / None.
    """

    print(";".join(sanitize(value) for value in (row.software, row.version, row.binary_path, row.bind_ip, row.port, row.connection_type, row.running, row.details)))


def header_line() -> str:
    """Return the output header line. / Вернуть строку заголовка отчета.

    Returns:
        Semicolon-separated header including scan_time. /
        Заголовок с разделителем `;`, включая scan_time.
    """

    return "nodename;os;appname;version;binpath;informsys;env;group;bindip;port;tls;run;details;scandate"


def row_to_line(
    row: Row,
    scan_time: str,
    inventory_is: str = "nd",
    env: str = "nd",
    group: str = "nd",
    nodename: str = "nd",
    os_name: str = "nd",
) -> str:
    """Format a row with scan time. / Отформатировать строку с временем сканирования.

    Args:
        row: Inventory row. / Строка инвентаризации.
        scan_time: Formatted scan timestamp. / Отформатированное время сканирования.
        inventory_is: Inventory system marker. / Маркер информационной системы.
        env: Environment marker. / Маркер окружения.
        group: Group marker. / Маркер группы.
        nodename: Scanned node name. / Имя сканируемого узла.
        os_name: Short operating system name. / Краткое имя ОС.

    Returns:
        Semicolon-separated line. / Строка с разделителем `;`.
    """

    values = (
        nodename or "nd",
        os_name or "nd",
        row.software,
        row.version,
        row.binary_path,
        inventory_is or "nd",
        env or "nd",
        group or "nd",
        row.bind_ip,
        row.port,
        row.connection_type,
        row.running,
        row.details,
        scan_time,
    )
    return ";".join(sanitize(value) for value in values)


def current_scan_time() -> str:
    """Return current scan time in the default format. / Вернуть текущее время сканирования в формате по умолчанию.

    Returns:
        Current local time formatted as dd-mm-yyyy HH:MM. /
        Текущее локальное время в формате dd-mm-yyyy HH:MM.
    """

    return datetime.now().strftime("%d-%m-%Y %H:%M")


def normalize_version(version: str) -> str:
    """Strip package release suffixes from versions. / Убрать release-суффиксы пакетов из версии.

    Args:
        version: Raw version string. / Исходная строка версии.

    Returns:
        Upstream-like version while preserving semantic suffixes such as -client. /
        Версия ПО с сохранением смысловых суффиксов вроде -client.
    """

    version = (version or "").strip()
    if not version:
        return ""
    version = version.split(":", 1)[-1]
    version = re.sub(r"(\+dfsg|\+deb|\+ubuntu).*$", "", version)
    if "-" in version:
        upstream, release = version.split("-", 1)
        # EN: Drop package release suffixes, but keep semantic suffixes like -client.
        # RU: Убираем release пакета, но сохраняем смысловые суффиксы вроде -client.
        if re.match(r"^(\d|el\d|ubuntu|deb|fc\d|redos|alt)", release.lower()):
            version = upstream
    return version


def append_version_suffix(version: str, suffix: str) -> str:
    """Append a semantic suffix to a version. / Добавить смысловой суффикс к версии.

    Args:
        version: Base version. / Базовая версия.
        suffix: Mode/runtime suffix. / Суффикс режима или runtime.

    Returns:
        Version with suffix, or normalized version when suffix is empty. /
        Версия с суффиксом либо нормализованная версия без суффикса.
    """

    version = normalize_version(version) or "unknown"
    suffix = (suffix or "").strip("-")
    if not suffix or version.endswith("-" + suffix):
        return version
    return f"{version}-{suffix}"


def first_version_token(text: str) -> str:
    """Extract the first version-like token from text. / Извлечь первый похожий на версию фрагмент.

    Args:
        text: Command output. / Вывод команды.

    Returns:
        Normalized version token or empty string. / Нормализованная версия или пустая строка.
    """

    match = re.search(r"\d+(?:\.[0-9A-Za-z]+)+(?:[A-Za-z][0-9]*)?", text or "")
    return normalize_version(match.group(0)) if match else ""


def version_sort_key(version: str) -> Tuple[object, ...]:
    """Build a natural-sort key for version strings. / Построить ключ естественной сортировки версий.

    Args:
        version: Version string. / Строка версии.

    Returns:
        Tuple suitable for sorted(). / Кортеж для sorted().
    """

    parts: List[object] = []
    for part in re.split(r"([0-9]+)", version):
        if part.isdigit():
            parts.append((0, int(part)))
        elif part:
            parts.append((1, part))
    return tuple(parts)


def port_sort_key(port: str) -> Tuple[int, object]:
    """Build a stable sort key for numeric ports and markers. / Построить ключ сортировки для портов и маркеров."""

    return (0, int(port)) if str(port).isdigit() else (1, port)


def canonical_software_name(name: str) -> str:
    """Map package, process, or binary names to canonical OSS names. / Канонизировать имя пакета, процесса или бинарника.

    Args:
        name: Raw package/process/binary name. / Исходное имя пакета, процесса или бинарника.

    Returns:
        Canonical software name. / Каноническое имя ПО.
    """

    raw = Path(name or "unknown").name
    lower = raw.lower()
    if lower in BINARY_TO_SOFTWARE:
        return BINARY_TO_SOFTWARE[lower]
    if lower in ("nginx", "nginx-core"):
        return "nginx"
    if lower in ("openssl", "openssl-libs", "libssl") or re.fullmatch(r"libssl\d+.*", lower):
        return "openssl"
    if lower in ("glibc", "glibc-common", "glibc-minimal-langpack", "libc6"):
        return "glibc"
    if lower in ("docker", "docker-ce", "moby-engine", "dockerd"):
        return "docker-ce"
    if lower in ("kernel", "kernel-core", "kernel-default", "kernel-lt", "kernel-ml", "linux-image") or lower.startswith("linux-image-"):
        return "kernel"
    if lower in ("openssh", "openssh-server"):
        return "openssh"
    if lower == "java" or lower == "javac" or "openjdk" in lower or lower.startswith("java-"):
        return "java"
    if lower in ("npm", "nodejs-npm"):
        return "npm"
    if lower in ("node", "nodejs") or lower.startswith("nodejs-"):
        return "nodejs"
    if lower == "yarn":
        return "yarn"
    if lower == "ansible" or lower.startswith("ansible-"):
        return "ansible"
    if lower == "molecule":
        return "molecule"
    if lower in ("vscode", "visual-studio-code", "code", "code-insiders"):
        return "vscode"
    if lower in ("vscode-server", "code-server"):
        return "vscode-server"
    if lower.startswith("pycharm"):
        return "pycharm"
    if lower in ("ollama",):
        return "ollama"
    if lower in ("llama", "lamma") or lower.startswith("llama-"):
        return "llama"
    if lower in ("google-chrome", "google-chrome-stable", "chrome") or lower.startswith("google-chrome-"):
        return "google-chrome"
    if lower in ("chromium", "chromium-browser") or lower.startswith("chromium-"):
        return "chromium"
    if lower in ("firefox", "firefox-esr"):
        return "firefox"
    if lower.startswith("yandex-browser"):
        return "yandex-browser"
    if lower.startswith("opera"):
        return "opera"
    if lower == "brave-browser":
        return "brave-browser"
    if lower.startswith("vivaldi"):
        return "vivaldi"
    if lower.startswith("microsoft-edge"):
        return "microsoft-edge"
    if lower == "codex":
        return "codex"
    if lower in ("claude", "claude-code"):
        return "claude-code"
    if lower in ("blackbox-exporter", "blackbox_exporter", "prometheus-blackbox-exporter"):
        return "blackbox-exporter"
    if lower in ("zabbix-agentd", "zabbix_agentd"):
        return "zabbix-agentd"
    if lower in ("zabbix-agent2", "zabbix_agent2"):
        return "zabbix-agent2"
    if lower in ("telegraf", "telegraph"):
        return "telegraf"
    if lower.startswith("wazuh-"):
        return "wazuh"
    if lower.startswith("greenplum-"):
        return "greenplum"
    if lower.startswith("hadoop-"):
        return "hadoop"
    if lower == "systemd" or lower.startswith("systemd-"):
        return "systemd"
    if lower in ("postgresql-client", "postgresql-client-common") or re.fullmatch(r"postgresql\d+-client", lower):
        return "psql"
    if lower in ("elasticsearch-exporter", "elasticsearch_exporter", "prometheus-elasticsearch-exporter"):
        return "elasticsearch-exporter"
    if lower in ("kesl", "kesl-control", "kav4fs", "klnagent", "kaspersky"):
        return "kaspersky"
    if lower == "python-unversioned-command":
        return "python"
    if lower == "python-pip":
        return "pip"
    if lower == "python2-pip":
        return "pip2"
    if lower == "python3-pip":
        return "pip3"
    if lower == "victoriametrics":
        return "victoria-metrics"
    return raw


def is_non_service_software(name: str) -> bool:
    """Classify CLI/library software that cannot be 'running'. / Определить CLI/библиотеки без состояния запуска.

    Args:
        name: Software name or alias. / Имя ПО или алиас.

    Returns:
        True when running should be reported as na. / True, если running должен быть na.
    """

    software = canonical_software_name(name).lower()
    if software in NON_SERVICE_SOFTWARE:
        return True
    if software.startswith("python") or software.startswith("pip"):
        return True
    return False


def is_auxiliary_package(name: str) -> bool:
    """Detect package fragments that are not standalone OSS instances. / Найти служебные подпакеты, не являющиеся экземплярами ПО.

    Args:
        name: Package name. / Имя пакета.

    Returns:
        True for libraries, docs, clients, and similar auxiliary packages. /
        True для библиотек, документации, клиентов и похожих подпакетов.
    """

    lower = name.lower()
    if lower in {
        "nginx", "openssl", "glibc", "kernel", "python", "python2", "python3",
        "pip", "pip2", "pip3",
    }:
        return False
    if not is_python_or_pip_runtime(lower) and (lower.startswith("python") or lower.startswith("pip")):
        return True
    suffixes = (
        "-client", "-clients", "-cli", "-common", "-config", "-data", "-devel",
        "-dev", "-doc", "-docs", "-filesystem", "-headers", "-engine",
        "-libs", "-libs-media", "-license", "-mimetypes", "-pkcs11", "-release",
        "-tools", "-utils",
    )
    if lower.startswith("lib") or any(lower.endswith(suffix) for suffix in suffixes):
        return True
    if "-langpack" in lower or "-locale" in lower or "-plugin" in lower or "-connector" in lower:
        return True
    return False


def is_python_or_pip_runtime(name: str) -> bool:
    """Check whether a Python/Pip package is an actual runtime or CLI. / Проверить, является ли Python/Pip пакет runtime или CLI.

    Args:
        name: Package name. / Имя пакета.

    Returns:
        True for runtime/CLI package names. / True для runtime/CLI пакетов.
    """

    return bool(re.fullmatch(r"(python|python2|python3|python\d+\.\d+|python-unversioned-command|pip|pip2|pip3|python-pip|python2-pip|python3-pip|python\d+\.\d+-pip)", name))


def collect_packages(inv: Inventory) -> None:
    """Collect installed software from the host package manager. / Собрать установленное ПО из пакетного менеджера хоста.

    Args:
        inv: Inventory state to update. / Состояние инвентаризации для обновления.

    Returns:
        None. Uses the first supported package manager found. /
        None. Использует первый найденный поддерживаемый пакетный менеджер.
    """

    # EN: Package managers are mutually exclusive here; the first available one wins.
    # RU: Пакетные менеджеры здесь взаимоисключающие; используется первый доступный.
    if command_exists("dpkg-query"):
        output = run_command(["dpkg-query", "-W", "-f=${binary:Package}\t${Version}\n"], 20)
        for line in output.splitlines():
            if "\t" in line:
                name, version = line.split("\t", 1)
                software = canonical_software_name(name)
                if is_auxiliary_package(name):
                    continue
                if not inv.should_collect_software(software):
                    continue
                inv.add_installed(name, version, package_binary_path(name, software))
        return
    if command_exists("rpm"):
        output = run_command(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\n"], 20)
        for line in output.splitlines():
            if "\t" in line:
                name, version = line.split("\t", 1)
                software = canonical_software_name(name)
                if is_auxiliary_package(name):
                    continue
                if not inv.should_collect_software(software):
                    continue
                inv.add_installed(name, version, package_binary_path(name, software))
        return
    if command_exists("apk"):
        for name in run_command(["apk", "info"], 20).splitlines():
            software = canonical_software_name(name)
            if is_auxiliary_package(name):
                continue
            if not inv.should_collect_software(software):
                continue
            version = first_version_token(run_command(["apk", "info", "-v", name], 5))
            inv.add_installed(name, version, package_binary_path(name, software))
        return
    if command_exists("pacman"):
        output = run_command(["pacman", "-Q"], 20)
        for line in output.splitlines():
            parts = line.split(maxsplit=1)
            if len(parts) == 2:
                software = canonical_software_name(parts[0])
                if is_auxiliary_package(parts[0]):
                    continue
                if not inv.should_collect_software(software):
                    continue
                inv.add_installed(parts[0], parts[1], package_binary_path(parts[0], software))


def package_for_path(path: str) -> str:
    """Resolve the package owning a path. / Определить пакет, которому принадлежит путь.

    Args:
        path: Filesystem path. / Путь в файловой системе.

    Returns:
        Package name or empty string when unmanaged/not found. /
        Имя пакета или пустая строка, если файл вне пакетов.
    """

    if not path:
        return ""
    if command_exists("dpkg-query"):
        output = run_command(["dpkg-query", "-S", path], 5)
        return output.split(":", 1)[0].strip() if ":" in output else ""
    if command_exists("rpm"):
        output = run_command(["rpm", "-qf", "--qf", "%{NAME}\n", path], 5).strip()
        output_lc = output.lower()
        if (
            not output
            or "is not owned" in output_lc
            or "not owned by any package" in output_lc
            or "не принадлежит" in output_lc
            or "не принадлежит ни одному" in output_lc
        ):
            return ""
        return output.splitlines()[0]
    if command_exists("pacman"):
        output = run_command(["pacman", "-Qo", path], 5)
        match = re.search(r"is owned by (\S+)", output)
        return match.group(1) if match else ""
    return ""


def package_version(package: str) -> str:
    """Read a package version from the package manager. / Прочитать версию пакета.

    Args:
        package: Package name. / Имя пакета.

    Returns:
        Normalized package version or empty string. / Нормализованная версия или пустая строка.
    """

    if not package:
        return ""
    if command_exists("dpkg-query"):
        lines = run_command(["dpkg-query", "-W", "-f=${Version}\n", package], 5).splitlines()
        return normalize_version(lines[0]) if lines else ""
    if command_exists("rpm"):
        return normalize_version(run_command(["rpm", "-q", "--qf", "%{VERSION}-%{RELEASE}\n", package], 5).strip())
    if command_exists("pacman"):
        parts = run_command(["pacman", "-Q", package], 5).split()
        return normalize_version(parts[1]) if len(parts) >= 2 else ""
    return ""


def binary_names_for_software(software: str) -> Set[str]:
    """Return known binary names for software. / Вернуть известные имена бинарников ПО.

    Args:
        software: Canonical or raw software name. / Каноническое или исходное имя ПО.

    Returns:
        Candidate binary basenames. / Возможные имена файлов бинарников.
    """

    software = canonical_software_name(software)
    names = {software}
    names.update(name for name, mapped in BINARY_TO_SOFTWARE.items() if canonical_software_name(mapped) == software)
    special = {
        "apache": {"apache2", "httpd"},
        "bind": {"named"},
        "elasticsearch-exporter": {"elasticsearch_exporter", "prometheus-elasticsearch-exporter"},
        "fluentbit": {"fluent-bit", "fluentbit"},
        "glibc": {"libc.so.6"},
        "java": {"java", "javac"},
        "nodejs": {"node", "nodejs"},
        "blackbox-exporter": {"blackbox_exporter", "blackbox-exporter"},
        "npm": {"npm"},
        "yarn": {"yarn"},
        "ansible": {"ansible", "ansible-playbook", "ansible-galaxy", "ansible-vault", "ansible-inventory", "ansible-doc"},
        "molecule": {"molecule"},
        "vscode": {"code", "code-insiders"},
        "vscode-server": {"code-server", "vscode-server", "node"},
        "pycharm": {"pycharm", "pycharm.sh"},
        "ollama": {"ollama"},
        "llama": {"llama", "lamma", "llama-cli", "llama-server"},
        "google-chrome": {"google-chrome", "google-chrome-stable", "chrome"},
        "chromium": {"chromium", "chromium-browser"},
        "firefox": {"firefox", "firefox-esr"},
        "yandex-browser": {"yandex-browser", "yandex-browser-stable"},
        "opera": {"opera", "opera-stable"},
        "brave-browser": {"brave-browser"},
        "vivaldi": {"vivaldi", "vivaldi-stable"},
        "microsoft-edge": {"microsoft-edge", "microsoft-edge-stable"},
        "codex": {"codex"},
        "claude-code": {"claude", "claude-code"},
        "kaspersky": {"kesl", "kesl-control", "kav4fs", "klnagent"},
        "kernel": {"vmlinuz", "vmlinux"},
        "node-exporter": {"node_exporter"},
        "openssh": {"sshd"},
        "rabbit-exporter": {"rabbitmq_exporter", "rabbit_exporter"},
        "systemd": {"systemd"},
        "victoria-metrics": {"victoriametrics", "victoria-metrics"},
        "greenplum": {"greenplum", "gpssh", "gpstart", "gpstop", "postgres"},
        "hadoop": {"hadoop", "hdfs", "yarn", "mapred"},
        "telegraf": {"telegraf"},
        "wazuh": {"wazuh-agentd", "wazuh-manager", "wazuh-analysisd", "wazuh-execd", "wazuh-logcollector"},
        "zabbix-agentd": {"zabbix_agentd", "zabbix-agentd"},
        "zabbix-agent2": {"zabbix_agent2", "zabbix-agent2"},
    }
    names.update(special.get(software, set()))
    return names


def package_files(package: str) -> List[str]:
    """List files installed by a package. / Перечислить файлы установленного пакета.

    Args:
        package: Package name. / Имя пакета.

    Returns:
        Absolute paths, or an empty list on unsupported managers/errors. /
        Абсолютные пути или пустой список при ошибке/неподдерживаемом менеджере.
    """

    if not package:
        return []
    if command_exists("dpkg-query"):
        return [line for line in run_command(["dpkg-query", "-L", package], 10).splitlines() if line.startswith("/")]
    if command_exists("rpm"):
        return [line for line in run_command(["rpm", "-ql", package], 10).splitlines() if line.startswith("/")]
    if command_exists("pacman"):
        output = run_command(["pacman", "-Ql", package], 10)
        return [line.split(maxsplit=1)[1] for line in output.splitlines() if len(line.split(maxsplit=1)) == 2]
    if command_exists("apk"):
        return [line for line in run_command(["apk", "info", "-L", package], 10).splitlines() if line.startswith("/")]
    return []


def executable_or_known_binary(path: str, software: str) -> bool:
    """Check whether a path can represent the main binary. / Проверить, может ли путь быть основным бинарником.

    Args:
        path: Candidate path. / Проверяемый путь.
        software: Canonical software name. / Каноническое имя ПО.

    Returns:
        True for executable files or known non-executable artifacts. /
        True для исполняемых файлов или известных специальных артефактов.
    """

    if software == "kernel":
        return Path(path).name.startswith(("vmlinuz", "vmlinux"))
    if software == "glibc" and Path(path).name in binary_names_for_software("glibc"):
        return True
    return os.path.isfile(path) and os.access(path, os.X_OK)


def find_binary_on_system(software: str) -> str:
    """Find a known binary in common system locations. / Найти известный бинарник в системных каталогах.

    Args:
        software: Canonical software name. / Каноническое имя ПО.

    Returns:
        Normalized path or empty string. / Нормализованный путь или пустая строка.
    """

    for name in sorted(binary_names_for_software(software)):
        resolved = shutil.which(name)
        if resolved and not has_home_prefix(resolved) and not is_container_path(resolved):
            return normalize_path(resolved)
    for root in ("/usr/sbin", "/usr/bin", "/usr/local/sbin", "/usr/local/bin", "/usr/lib/systemd", "/usr/lib64", "/lib64", "/boot"):
        for name in sorted(binary_names_for_software(software)):
            path = os.path.join(root, name)
            if os.path.exists(path) and not has_home_prefix(path) and not is_container_path(path):
                return normalize_path(path)
    return ""


def package_binary_path(package: str, software: str) -> str:
    """Find the best representative binary path for a package. / Найти лучший путь бинарника для пакета.

    Args:
        package: Package name. / Имя пакета.
        software: Canonical software name. / Каноническое имя ПО.

    Returns:
        Preferred binary path, or empty string when unknown. /
        Предпочтительный путь к бинарнику или пустая строка.
    """

    software = canonical_software_name(software)
    names = binary_names_for_software(software)
    candidates: List[str] = []
    for path in package_files(package):
        if has_home_prefix(path) or is_container_path(path):
            continue
        base = Path(path).name
        if base in names and executable_or_known_binary(path, software):
            candidates.append(path)
    if candidates:
        if software == "systemd":
            for candidate in sorted(candidates):
                if Path(candidate).name == "systemd":
                    return normalize_path(candidate)
        if software == "glibc":
            for candidate in sorted(candidates):
                if Path(candidate).name.startswith("libc-") or Path(candidate).name == "libc.so.6":
                    return normalize_path(candidate)
        return normalize_path(sorted(candidates, key=lambda item: ("/sbin/" not in item and "/bin/" not in item, len(item), item))[0])
    return find_binary_on_system(software)


def probe_version(exe: str, software: str) -> str:
    """Probe software version by executing a binary. / Получить версию запуском бинарника.

    Args:
        exe: Executable path. / Путь к исполняемому файлу.
        software: Canonical software name. / Каноническое имя ПО.

    Returns:
        Normalized version, or empty string on failure/timeout. /
        Нормализованная версия или пустая строка при ошибке/таймауте.
    """

    if not exe or not os.access(exe, os.X_OK):
        return ""
    exe_base = Path(exe).name.lower()
    if software == "vscode-server" and exe_base == "node":
        return ""
    if software == "pycharm" and exe_base in ("java", "java64"):
        return ""
    commands = VERSION_COMMANDS.get(software, [["--version"], ["-v"], ["version"]])
    probe_env = None
    if software in {"ansible", "molecule"}:
        probe_env = {
            "HOME": "/tmp",
            "ANSIBLE_LOCAL_TEMP": "/tmp/.ansible/tmp",
            "ANSIBLE_REMOTE_TEMP": "/tmp/.ansible/tmp",
        }
    for args in commands:
        output = run_command([exe, *args], 3, env=probe_env)
        if "traceback" in output.lower():
            continue
        version = first_version_token(output)
        if version:
            return version
    return ""


def read_file(path: str) -> str:
    """Read a text file safely. / Безопасно прочитать текстовый файл.

    Args:
        path: File path. / Путь к файлу.

    Returns:
        File text or empty string on OSError. / Текст файла или пустая строка при OSError.
    """

    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def read_cmdline(pid: int) -> str:
    """Read a process command line from /proc. / Прочитать командную строку процесса из /proc.

    Args:
        pid: Process ID. / PID процесса.

    Returns:
        Space-separated command line or empty string. / Командная строка через пробелы или пустая строка.
    """

    try:
        data = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return ""
    return data.replace(b"\0", b" ").decode("utf-8", "replace").strip()


def read_process(pid: int) -> Optional[ProcessInfo]:
    """Read normalized metadata for one process. / Прочитать нормализованные данные процесса.

    Args:
        pid: Process ID. / PID процесса.

    Returns:
        ProcessInfo or None when the process disappeared/unreadable. /
        ProcessInfo или None, если процесс исчез или недоступен.
    """

    try:
        exe = os.path.realpath(os.readlink(f"/proc/{pid}/exe"))
    except OSError:
        exe = ""
    comm = read_file(f"/proc/{pid}/comm").strip()
    cmdline = read_cmdline(pid)
    if not exe and not comm:
        return None
    return ProcessInfo(pid=pid, exe=exe, comm=comm, cmdline=cmdline)


def has_home_prefix(path: str) -> bool:
    """Check whether a path is under /home. / Проверить, находится ли путь под /home.

    Args:
        path: Filesystem path. / Путь в файловой системе.

    Returns:
        True for /home and descendants. / True для /home и вложенных путей.
    """

    normalized = os.path.realpath(path or "")
    return normalized == "/home" or normalized.startswith("/home/")


def should_skip_home_path(path: str, scan_home: bool) -> bool:
    """Check whether a /home path should be skipped. / Проверить, нужно ли пропустить путь в /home.

    Args:
        path: Filesystem path. / Путь в файловой системе.
        scan_home: Allow scanning /home when true. / Разрешить сканирование /home при True.

    Returns:
        True when the path is under /home and scan_home is false. /
        True, если путь в /home и scan_home равен false.
    """

    return (not scan_home) and has_home_prefix(path)


def decode_mountinfo_path(path: str) -> str:
    """Decode a mountinfo path field. / Декодировать поле пути из mountinfo.

    Args:
        path: Raw mountinfo path with octal escapes. / Сырой путь mountinfo с octal escapes.

    Returns:
        Decoded filesystem path. / Декодированный путь файловой системы.
    """

    def replace_match(match: re.Match) -> str:
        return chr(int(match.group(1), 8))

    return re.sub(r"\\([0-7]{3})", replace_match, path or "")


def network_mount_points(mountinfo_path: str = "/proc/self/mountinfo") -> List[str]:
    """Return network filesystem mount points. / Вернуть точки монтирования сетевых ФС.

    Args:
        mountinfo_path: Mountinfo file path. / Путь к файлу mountinfo.

    Returns:
        Sorted real paths mounted as NAS/network filesystems. /
        Отсортированные real paths, смонтированные как NAS/network filesystems.
    """

    mount_points: Set[str] = set()
    for line in read_file(mountinfo_path).splitlines():
        before, separator, after = line.partition(" - ")
        if not separator:
            continue
        fields = before.split()
        filesystem_fields = after.split()
        if len(fields) < 5 or not filesystem_fields:
            continue
        filesystem_type = filesystem_fields[0].lower()
        if filesystem_type not in NETWORK_FILESYSTEM_TYPES:
            continue
        mount_point = decode_mountinfo_path(fields[4])
        if not mount_point:
            continue
        mount_points.add(os.path.realpath(mount_point))
    return sorted(mount_points)


def is_under_path(path: str, root: str) -> bool:
    """Check whether a path is root or its descendant. / Проверить путь под корнем.

    Args:
        path: Candidate path. / Проверяемый путь.
        root: Root path. / Корневой путь.

    Returns:
        True when path equals root or is below it. /
        True, если path равен root или находится ниже.
    """

    if not path or not root:
        return False
    if root == "/":
        return path.startswith("/")
    return path == root or path.startswith(root.rstrip("/") + "/")


def is_network_mount_path(path: str, mount_points: Sequence[str]) -> bool:
    """Check whether a path is on a network mount. / Проверить путь на сетевом mount.

    Args:
        path: Filesystem path. / Путь файловой системы.
        mount_points: Network mount point paths. / Точки монтирования сетевых ФС.

    Returns:
        True when path is a NAS mount point or descendant. /
        True, если путь является NAS mount point или находится внутри него.
    """

    try:
        normalized = os.path.realpath(path or "")
    except OSError:
        normalized = path or ""
    return any(is_under_path(normalized, mount_point) for mount_point in mount_points)


def virtualenv_root(path: str) -> str:
    """Return virtualenv root for a binary path. / Вернуть корень virtualenv для пути к бинарнику.

    Args:
        path: Binary path. / Путь к бинарнику.

    Returns:
        Virtualenv root path or empty string. / Корень virtualenv или пустую строку.
    """

    try:
        current = Path(os.path.realpath(path or ""))
    except OSError:
        return ""
    for parent in [current.parent, *current.parents]:
        if (parent / "pyvenv.cfg").is_file():
            return str(parent)
        if parent.name == "bin":
            root = parent.parent
            if (parent / "activate").exists() and (root / "lib").exists():
                return str(root)
    return ""


def append_detail(details: str, extra: str) -> str:
    """Append one comma-separated detail value. / Добавить значение в details через запятую.

    Args:
        details: Existing details string. / Текущая строка details.
        extra: New detail value. / Новое значение details.

    Returns:
        Combined details string. / Объединенная строка details.
    """

    if not extra:
        return details
    return f"{details},{extra}" if details else extra


def virtualenv_detail(path: str) -> str:
    """Build details value for virtualenv paths. / Собрать details для путей внутри virtualenv.

    Args:
        path: Binary path. / Путь к бинарнику.

    Returns:
        venv=<path> or empty string. / venv=<path> или пустую строку.
    """

    root = virtualenv_root(path)
    return f"venv={root}" if root else ""


def has_container_marker_text(text: str) -> bool:
    """Detect container markers in cgroup-like text. / Найти контейнерные маркеры в тексте cgroup.

    Args:
        text: cgroup or command metadata. / Данные cgroup или команды.

    Returns:
        True when containerd/kubelet markers look container-specific. /
        True, если маркеры containerd/kubelet похожи на контейнерные.
    """

    lower = (text or "").lower()
    if "kubelet" in lower and ("pod" in lower or "pods" in lower):
        return True
    if "containerd" in lower and ("task" in lower or "snapshot" in lower or re.search(r"[0-9a-f]{32,64}", lower)):
        return True
    return False


def has_container_root_mount(mountinfo: str) -> bool:
    """Detect container root filesystems from mountinfo. / Найти контейнерную root-ФС по mountinfo.

    Args:
        mountinfo: /proc/<pid>/mountinfo text. / Текст /proc/<pid>/mountinfo.

    Returns:
        True when the root mount is overlay/container-backed. /
        True, если корневой mount похож на overlay/container.
    """

    for line in (mountinfo or "").splitlines():
        parts = line.split()
        if len(parts) < 10 or "-" not in parts:
            continue
        if parts[4] != "/":
            continue
        separator = parts.index("-")
        fstype = parts[separator + 1] if separator + 1 < len(parts) else ""
        root = parts[3].lower()
        source = parts[separator + 2].lower() if separator + 2 < len(parts) else ""
        return fstype == "overlay" or any(marker in root or marker in source for marker in CONTAINER_MARKERS)
    return False


def is_container_path(path: str) -> bool:
    """Check container storage markers in path components. / Проверить маркеры контейнерного storage в компонентах пути.

    Args:
        path: Filesystem path. / Путь в файловой системе.

    Returns:
        True when path components include containerd/kubelet/overlay. /
        True, если компоненты содержат containerd/kubelet/overlay.
    """

    parts = Path(os.path.realpath(path or "")).parts[:-1]
    return any(marker in part.lower() for part in parts for marker in CONTAINER_MARKERS)


def is_container_process(pid: int) -> bool:
    """Check whether a process appears to run inside a container. / Проверить, похож ли процесс на контейнерный.

    Args:
        pid: Process ID. / PID процесса.

    Returns:
        True for container-like cgroup or root mount metadata. /
        True при контейнерных cgroup или root mount.
    """

    cgroup = read_file(f"/proc/{pid}/cgroup")
    mountinfo = read_file(f"/proc/{pid}/mountinfo")
    return has_container_marker_text(cgroup) or has_container_root_mount(mountinfo)


def software_from_path_or_name(path_or_name: str, cmdline: str = "") -> str:
    """Infer software name from a path/process name. / Вывести имя ПО из пути или имени процесса.

    Args:
        path_or_name: Executable path or process name. / Путь к бинарнику или имя процесса.
        cmdline: Optional full command line. / Полная командная строка, если есть.

    Returns:
        Canonical software name. / Каноническое имя ПО.
    """

    path_text = f"{path_or_name or ''} {cmdline or ''}".lower()
    if ".vscode-server" in path_text or "code-server" in path_text:
        return "vscode-server"
    if "pycharm" in path_text:
        return "pycharm"

    base = Path(path_or_name or "").name
    lower = base.lower()
    if lower == "java":
        jar = re.search(r"([^ ]+)\.jar", cmdline)
        return Path(jar.group(1)).name if jar else "java"
    if re.fullmatch(r"python\d+(\.\d+)?", lower):
        return "python2" if lower.startswith("python2") else "python3" if lower.startswith("python3") else "python"
    if re.fullmatch(r"pip\d+(\.\d+)?", lower):
        return "pip2" if lower.startswith("pip2") else "pip3" if lower.startswith("pip3") else "pip"
    return canonical_software_name(base)


def shell_tokens(text: str) -> List[str]:
    """Split shell-like command text safely. / Безопасно разбить shell-подобную команду.

    Args:
        text: Command line text. / Текст командной строки.

    Returns:
        Parsed tokens, falling back to whitespace split on parse errors. /
        Список токенов, при ошибке — разбиение по пробелам.
    """

    try:
        return shlex.split(text or "")
    except ValueError:
        return (text or "").split()


def openvpn_config_paths(proc: ProcessInfo) -> List[str]:
    """Extract OpenVPN config paths from process arguments. / Извлечь пути конфигов OpenVPN из аргументов.

    Args:
        proc: OpenVPN process metadata. / Данные процесса OpenVPN.

    Returns:
        Absolute or original config paths. / Абсолютные или исходные пути конфигов.
    """

    tokens = shell_tokens(proc.cmdline)
    paths: List[str] = []
    workdir = ""
    for index, token in enumerate(tokens):
        if token == "--cd" and index + 1 < len(tokens):
            workdir = tokens[index + 1]
        elif token.startswith("--cd="):
            workdir = token.split("=", 1)[1]
        if token in ("--config", "config") and index + 1 < len(tokens):
            paths.append(tokens[index + 1])
        elif token.startswith("--config="):
            paths.append(token.split("=", 1)[1])
    if not workdir:
        try:
            workdir = os.path.realpath(os.readlink(f"/proc/{proc.pid}/cwd"))
        except OSError:
            workdir = ""
    return [path if os.path.isabs(path) or not workdir else os.path.join(workdir, path) for path in paths]


def openvpn_mode_from_text(text: str) -> str:
    """Detect OpenVPN client/server mode from config text. / Определить режим OpenVPN из текста конфига.

    Args:
        text: OpenVPN configuration text. / Текст конфигурации OpenVPN.

    Returns:
        server, client, or empty string when unknown. / server, client или пустая строка.
    """

    client = False
    server = False
    for raw_line in (text or "").splitlines():
        line = raw_line.split("#", 1)[0].split(";", 1)[0].strip().lower()
        if not line:
            continue
        if re.match(r"^(client|tls-client|pull)\b", line):
            client = True
        if re.match(r"^(server|server-bridge|tls-server)\b", line) or line == "mode server":
            server = True
    if server:
        return "server"
    if client:
        return "client"
    return ""


def openvpn_mode(proc: ProcessInfo) -> str:
    """Detect OpenVPN mode from cmdline and config files. / Определить режим OpenVPN по cmdline и конфигам.

    Args:
        proc: OpenVPN process metadata. / Данные процесса OpenVPN.

    Returns:
        server, client, or unknown. / server, client или unknown.
    """

    cmdline = proc.cmdline.lower()
    if re.search(r"(^|\s)(--server|--server-bridge|--tls-server|--mode\s+server)(\s|=|$)", cmdline):
        return "server"
    if re.search(r"(^|\s)(--client|--tls-client|--pull)(\s|=|$)", cmdline):
        return "client"
    for config_path in openvpn_config_paths(proc):
        if has_home_prefix(config_path) or is_container_path(config_path):
            continue
        mode = openvpn_mode_from_text(read_file(config_path))
        if mode:
            return mode
    return "unknown"


def process_version_suffix(software: str, proc: ProcessInfo) -> str:
    """Return runtime/mode suffix for version field. / Вернуть суффикс режима для поля version.

    Args:
        software: Canonical software name. / Каноническое имя ПО.
        proc: Process metadata. / Данные процесса.

    Returns:
        Suffix such as client/server/quarkus/wildfly, or empty string. /
        Суффикс client/server/quarkus/wildfly или пустая строка.
    """

    lower = software.lower()
    cmdline = proc.cmdline.lower()
    if lower == "consul":
        if "-server" in cmdline or "server=true" in cmdline or "server = true" in cmdline:
            return "server"
        return "client"
    if "keycloak" in lower:
        if "quarkus" in cmdline or "kc.sh" in cmdline or "keycloak.conf" in cmdline:
            return "quarkus"
        if "wildfly" in cmdline or "jboss-modules.jar" in cmdline or "standalone.sh" in cmdline or "domain.sh" in cmdline:
            return "wildfly"
        return "unknown"
    if lower == "openvpn":
        return openvpn_mode(proc)
    return ""


def is_docker_proxy_process(proc: ProcessInfo) -> bool:
    """Check for Docker userland proxy process. / Проверить процесс docker-proxy.

    Args:
        proc: Process metadata. / Данные процесса.

    Returns:
        True when executable/comm basename is docker-proxy. /
        True, если basename равен docker-proxy.
    """

    return Path(proc.exe or proc.comm).name == "docker-proxy"


def should_ignore_process(proc: ProcessInfo) -> bool:
    """Suppress helper processes that are not OSS instances. / Подавить helper-процессы, не являющиеся экземплярами ПО.

    Args:
        proc: Process metadata. / Данные процесса.

    Returns:
        True for known helpers such as docker-proxy and systemd workers. /
        True для известных helper-ов вроде docker-proxy и systemd workers.
    """

    base = Path(proc.exe or proc.comm).name
    if base in IGNORED_PROCESS_BASENAMES:
        return True
    if base.startswith("containerd-shim"):
        return True
    if base.startswith("systemd-"):
        return True
    return False


def identify_process(proc: ProcessInfo) -> Tuple[str, str, str, str, bool]:
    """Identify software, version, path, and package ownership for a process. / Определить ПО, версию, путь и пакет процесса.

    Args:
        proc: Process metadata. / Данные процесса.

    Returns:
        Tuple of software, version, binary_path, details, is_packaged. /
        Кортеж software, version, binary_path, details, is_packaged.
    """

    if is_docker_proxy_process(proc):
        return "docker-proxy", "unknown", normalize_path(proc.exe), f"source=process,pid={proc.pid}", False

    package = package_for_path(proc.exe)
    if package:
        software = canonical_software_name(package)
        version = append_version_suffix(package_version(package), process_version_suffix(software, proc))
        binary_path = normalize_path(proc.exe) or package_binary_path(package, software)
        return software, version or "unknown", binary_path, "", True
    software = software_from_path_or_name(proc.exe or proc.comm, proc.cmdline)
    version = append_version_suffix(probe_version(proc.exe, software), process_version_suffix(software, proc))
    binary_path = normalize_path(proc.exe)
    details = append_detail(f"source=process,pid={proc.pid}", virtualenv_detail(binary_path))
    return software, version or "unknown", binary_path, details, False


def iter_processes(scan_home: bool = False) -> Iterable[ProcessInfo]:
    """Iterate host processes from /proc. / Перебрать процессы хоста из /proc.

    Returns:
        ProcessInfo items excluding self, optional /home binaries, and container processes. /
        ProcessInfo без текущего процесса, опционально /home бинарников и контейнерных процессов.
    """

    proc_root = Path("/proc")
    if not proc_root.exists():
        return
    current_pid = os.getpid()
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == current_pid:
            continue
        proc = read_process(pid)
        if not proc:
            continue
        if proc.exe and (should_skip_home_path(proc.exe, scan_home) or is_container_path(proc.exe)):
            continue
        if is_container_process(pid):
            continue
        yield proc


def iter_ps_aux_processes(seen_pids: Set[int], scan_home: bool = False) -> Iterable[ProcessInfo]:
    """Fallback process iterator using ps auxww. / Резервный перебор процессов через ps auxww.

    Args:
        seen_pids: PIDs already collected from /proc. / PID, уже собранные из /proc.
        scan_home: Allow /home process binaries. / Разрешить бинарники процессов из /home.

    Returns:
        Additional ProcessInfo items when /proc metadata was incomplete. /
        Дополнительные ProcessInfo, если данных /proc было недостаточно.
    """

    if not command_exists("ps"):
        return
    current_pid = os.getpid()
    output = run_command(["ps", "auxww"], 10)
    for line in output.splitlines()[1:]:
        parts = line.split(None, 10)
        if len(parts) < 11 or not parts[1].isdigit():
            continue
        pid = int(parts[1])
        if pid == current_pid or pid in seen_pids:
            continue
        command = parts[10]
        if has_container_marker_text(command):
            continue
        try:
            argv = shlex.split(command)
        except ValueError:
            argv = command.split()
        if not argv:
            continue
        exe = argv[0]
        if not os.path.isabs(exe):
            resolved = shutil.which(exe)
            exe = resolved or exe
        exe = os.path.realpath(exe)
        if should_skip_home_path(exe, scan_home) or is_container_path(exe):
            continue
        if os.path.exists(f"/proc/{pid}") and is_container_process(pid):
            continue
        yield ProcessInfo(pid=pid, exe=exe if os.path.exists(exe) else "", comm=Path(argv[0]).name, cmdline=command)


def collect_processes(inv: Inventory, scan_home: bool = False) -> Dict[int, Tuple[str, str, str, str, bool]]:
    """Collect running process evidence. / Собрать признаки запущенных процессов.

    Args:
        inv: Inventory state to update. / Состояние инвентаризации для обновления.
        scan_home: Allow /home process binaries. / Разрешить бинарники процессов из /home.

    Returns:
        Mapping pid -> identified process tuple. / Словарь pid -> данные идентификации процесса.
    """

    processes: Dict[int, Tuple[str, str, str, str, bool]] = {}
    for proc in iter_processes(scan_home=scan_home):
        if should_ignore_process(proc):
            continue
        software, version, binary_path, details, is_packaged = identify_process(proc)
        processes[proc.pid] = (software, version, binary_path, details, is_packaged)
        if is_packaged:
            inv.add_installed(software, version, binary_path)
            inv.mark_running(software, version, binary_path)
        else:
            if software not in inv.package_softwares or (software, version, binary_path) not in inv.installed:
                inv.add_unmanaged(software, version, binary_path, details)
                inv.mark_running(software, version, binary_path, details)
    for proc in iter_ps_aux_processes(set(processes), scan_home=scan_home):
        if should_ignore_process(proc):
            continue
        software, version, binary_path, details, is_packaged = identify_process(proc)
        processes[proc.pid] = (software, version, binary_path, details, is_packaged)
        if is_packaged:
            inv.add_installed(software, version, binary_path)
            inv.mark_running(software, version, binary_path)
        elif software not in inv.package_softwares or (software, version, binary_path) not in inv.installed:
            inv.add_unmanaged(software, version, binary_path, details)
            inv.mark_running(software, version, binary_path, details)
    return processes


def extract_pids(text: str) -> Set[int]:
    """Extract PIDs from ss process metadata. / Извлечь PID из metadata команды ss.

    Args:
        text: ss users:(...) text. / Текст users:(...) из ss.

    Returns:
        Set of PIDs. / Множество PID.
    """

    return {int(pid) for pid in re.findall(r"pid=(\d+)", text or "")}


def port_from_address(address: str) -> str:
    """Extract TCP/UDP port from a local address string. / Извлечь порт из строки локального адреса.

    Args:
        address: Address from ss output. / Адрес из вывода ss.

    Returns:
        Port string or empty string. / Строка порта или пустая строка.
    """

    match = re.search(r":(\d+)$", address.strip('"'))
    return match.group(1) if match else ""


def bind_ip_from_address(address: str) -> str:
    """Extract bind IP from an ss local address. / Извлечь bind IP из локального адреса ss."""

    address = address.strip().strip('"')
    if not address:
        return "unknown"
    if address.startswith("["):
        match = re.match(r"^\[(.*)\]:(\d+)$", address)
        if match:
            return normalize_bind_ip(match.group(1))
    match = re.match(r"^(.*):(\d+)$", address)
    if match:
        return normalize_bind_ip(match.group(1))
    return "unknown"


def normalize_bind_ip(bind_ip: str) -> str:
    """Normalize wildcard listener addresses. / Нормализовать wildcard-адреса прослушивания."""

    bind_ip = (bind_ip or "").strip()
    if bind_ip in ("", "*"):
        return "0.0.0.0"
    if bind_ip in ("::", ":::"):
        return "::"
    return bind_ip


def collect_socket_pid_map() -> Dict[str, Set[int]]:
    """Map socket inodes to owning PIDs. / Сопоставить inode сокетов с PID владельцев.

    Returns:
        Mapping inode -> set of PIDs. / Словарь inode -> множество PID.
    """

    mapping: Dict[str, Set[int]] = {}
    for proc_fd in Path("/proc").glob("[0-9]*/fd/*"):
        try:
            link = os.readlink(proc_fd)
        except OSError:
            continue
        match = re.fullmatch(r"socket:\[(\d+)\]", link)
        if not match:
            continue
        pid = int(proc_fd.parts[2])
        mapping.setdefault(match.group(1), set()).add(pid)
    return mapping


def proc_net_port(local_address: str) -> str:
    """Parse a hex port from /proc/net address. / Разобрать hex-порт из адреса /proc/net.

    Args:
        local_address: /proc/net local_address value. / Значение local_address из /proc/net.

    Returns:
        Decimal port string or empty string. / Десятичный порт или пустая строка.
    """

    try:
        return str(int(local_address.rsplit(":", 1)[1], 16))
    except (IndexError, ValueError):
        return ""


def proc_net_bind_ip(local_address: str, proto: str) -> str:
    """Parse a bind IP from /proc/net address. / Разобрать bind IP из адреса /proc/net."""

    try:
        ip_hex = local_address.rsplit(":", 1)[0]
        if len(ip_hex) == 8:
            if ip_hex == "00000000":
                return "0.0.0.0"
            raw = bytes.fromhex(ip_hex)
            return socket.inet_ntop(socket.AF_INET, raw[::-1])
        if ip_hex == "0" * 32:
            return "::"
        return socket.inet_ntop(socket.AF_INET6, bytes.fromhex(ip_hex))
    except (OSError, ValueError):
        return "unknown"


def probe_host_for_bind_ip(bind_ip: str) -> str:
    """Choose a local probe target for a bind IP. / Выбрать локальную цель проверки для bind IP."""

    if bind_ip in ("", "unknown", "0.0.0.0", "*"):
        return "127.0.0.1"
    if bind_ip == "::":
        return "::1"
    return bind_ip


def openssl_connect_target(host: str, port: str) -> str:
    """Format an openssl s_client connect target. / Отформатировать target для openssl s_client."""

    return f"[{host}]:{port}" if ":" in host and not host.startswith("[") else f"{host}:{port}"


def probe_connection_type(port: str, software: str, bind_ip: str = "") -> str:
    """Probe whether a TCP listener expects plain TLS/mTLS/plain. / Проверить тип TCP-соединения plain/TLS/mTLS.

    Args:
        port: Host TCP port. / TCP-порт хоста.
        software: Software name for context. / Имя ПО для контекста.
        bind_ip: Listener bind address. / Адрес bind listener-а.

    Returns:
        tls, mtls, plain, or unknown. / tls, mtls, plain или unknown.

    Error handling:
        EN: Network and TLS errors are converted to best-effort labels; they do
        not fail the whole scan.
        RU: Ошибки сети и TLS превращаются в best-effort labels и не прерывают
        весь scan.
    """

    if not port:
        return "unknown"
    probe_host = probe_host_for_bind_ip(bind_ip)
    try:
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        with socket.create_connection((probe_host, int(port)), timeout=3) as sock:
            with context.wrap_socket(sock, server_hostname="localhost") as tls_sock:
                cert = tls_sock.getpeercert()
                _ = cert
        return "tls"
    except ssl.SSLError as exc:
        text = str(exc).lower()
        if "certificate required" in text or "tlsv13 alert certificate required" in text:
            return "mtls"
        return "plain"
    except (OSError, ValueError):
        # EN: Python TLS probing can fail before enough protocol details are known.
        # RU: Python TLS probing может завершиться до получения деталей протокола.
        if command_exists("openssl"):
            output = run_command(["openssl", "s_client", "-connect", openssl_connect_target(probe_host, port), "-servername", "localhost"], 4)
            lower = output.lower()
            if "acceptable client certificate ca names" in lower or "certificate required" in lower:
                return "mtls"
            if "server certificate" in lower or "new, tls" in lower or "protocol version:" in lower:
                return "tls"
        return "unknown"


def parse_flag_value(tokens: Sequence[str], *names: str) -> str:
    """Read a flag value from tokenized command arguments. / Прочитать значение флага из токенов команды.

    Args:
        tokens: Command tokens. / Токены команды.
        names: Accepted flag names. / Допустимые имена флагов.

    Returns:
        Flag value or empty string. / Значение флага или пустая строка.
    """

    for index, token in enumerate(tokens):
        for name in names:
            if token == name and index + 1 < len(tokens):
                return tokens[index + 1]
            if token.startswith(name + "="):
                return token.split("=", 1)[1]
    return ""


def parse_docker_proxy(proc: ProcessInfo) -> Dict[str, str]:
    """Parse Docker proxy port mapping arguments. / Разобрать аргументы проброса порта docker-proxy.

    Args:
        proc: docker-proxy process metadata. / Данные процесса docker-proxy.

    Returns:
        Dict with proto, host_port, container_ip, and container_port. /
        Словарь proto, host_port, container_ip и container_port.
    """

    tokens = shell_tokens(proc.cmdline)
    return {
        "proto": parse_flag_value(tokens, "-proto", "--proto") or "tcp",
        "host_port": parse_flag_value(tokens, "-host-port", "--host-port"),
        "container_ip": parse_flag_value(tokens, "-container-ip", "--container-ip"),
        "container_port": parse_flag_value(tokens, "-container-port", "--container-port"),
    }


def image_to_software_version(image: str) -> Tuple[str, str]:
    """Infer software and version from a container image reference. / Определить ПО и версию из имени container image.

    Args:
        image: Image reference, optionally tagged. / Имя образа, возможно с tag.

    Returns:
        Tuple of canonical software and version/tag or unknown. /
        Кортеж канонического ПО и версии/tag или unknown.
    """

    image = (image or "").split("@", 1)[0]
    image_name, tag = (image.rsplit(":", 1) + [""])[:2] if ":" in image.rsplit("/", 1)[-1] else (image, "")
    software = canonical_software_name(Path(image_name).name)
    if software == "unknown" or not software:
        software = Path(image_name).name or "unknown"
    version = tag if tag and tag != "latest" and re.search(r"\d", tag) else "unknown"
    return software, normalize_version(version) or "unknown"


def docker_inspect_containers() -> List[dict]:
    """Inspect running Docker containers. / Получить docker inspect для запущенных контейнеров.

    Returns:
        List of inspect dictionaries, or empty list when Docker is unavailable. /
        Список словарей inspect или пустой список, если Docker недоступен.
    """

    if not command_exists("docker"):
        return []
    ids = run_command(["docker", "ps", "-q"], 8).splitlines()
    ids = [item.strip() for item in ids if item.strip()]
    if not ids:
        return []
    output = run_command(["docker", "inspect", *ids], 15)
    try:
        data = json.loads(output)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def container_ips(container: dict) -> Set[str]:
    """Return container IP addresses from inspect data. / Вернуть IP-адреса контейнера из inspect.

    Args:
        container: Docker inspect object. / Объект docker inspect.

    Returns:
        Set of IP addresses. / Множество IP-адресов.
    """

    networks = (((container.get("NetworkSettings") or {}).get("Networks")) or {})
    ips = set()
    for network in networks.values():
        ip = (network or {}).get("IPAddress")
        if ip:
            ips.add(ip)
    return ips


def container_name(container: dict) -> str:
    """Return a stable Docker container display name. / Вернуть стабильное имя контейнера Docker.

    Args:
        container: Docker inspect object. / Объект docker inspect.

    Returns:
        Name, short ID, or unknown. / Имя, короткий ID или unknown.
    """

    name = str(container.get("Name") or "").strip("/")
    return name or str(container.get("Id") or "")[:12] or "unknown"


def find_container_for_proxy(proxy: Dict[str, str]) -> Optional[dict]:
    """Find the Docker container targeted by docker-proxy. / Найти контейнер, на который указывает docker-proxy.

    Args:
        proxy: Parsed docker-proxy metadata. / Разобранные данные docker-proxy.

    Returns:
        Docker inspect object or None. / Объект docker inspect или None.
    """

    container_ip = proxy.get("container_ip", "")
    for container in docker_inspect_containers():
        if container_ip and container_ip in container_ips(container):
            return container
    return None


def add_docker_proxy_listener(inv: Inventory, proc: ProcessInfo, bind_ip: str, host_port: str) -> bool:
    """Convert docker-proxy listener into the containerized app row. / Преобразовать docker-proxy listener в строку приложения контейнера.

    Args:
        inv: Inventory state to update. / Состояние инвентаризации.
        proc: docker-proxy process. / Процесс docker-proxy.
        bind_ip: Published host bind IP. / IP публикации на хосте.
        host_port: Published host port. / Опубликованный порт хоста.

    Returns:
        True when a container application row was added. /
        True, если добавлена строка приложения контейнера.
    """

    # EN: docker-proxy is only a host-side port forwarder; report the target app.
    # RU: docker-proxy только пробрасывает порт на хосте; выводим целевое приложение.
    proxy = parse_docker_proxy(proc)
    if proxy.get("host_port") and proxy["host_port"] != host_port:
        return False
    container = find_container_for_proxy(proxy)
    if not container:
        return False
    image = ((container.get("Config") or {}).get("Image")) or ""
    software, version = image_to_software_version(image)
    if not inv.is_interesting(software):
        return False
    name = container_name(container)
    binary_path = f"container:docker:{name}"
    conn = probe_connection_type(host_port, software, bind_ip) if proxy.get("proto", "tcp") == "tcp" else "unknown"
    details_parts = [f"runtime=docker", f"image={image}"]
    if proxy.get("container_port"):
        details_parts.append(f"container_port={proxy['container_port']}")
    if proxy.get("container_ip"):
        details_parts.append(f"container_ip={proxy['container_ip']}")
    inv.add_listener(software, version, binary_path, bind_ip, host_port, conn, ",".join(details_parts))
    return True


def add_listener_for_pid(
    inv: Inventory,
    processes: Dict[int, Tuple[str, str, str, str, bool]],
    pid: int,
    proto: str,
    bind_ip: str,
    port: str,
    skip_containers: bool = False,
    scan_home: bool = False,
) -> None:
    """Attach one listening port to the owning process/application. / Привязать слушающий порт к процессу или приложению.

    Args:
        inv: Inventory state to update. / Состояние инвентаризации.
        processes: Existing process identification map. / Карта уже распознанных процессов.
        pid: Listener owner PID. / PID владельца listener.
        proto: tcp or udp. / tcp или udp.
        bind_ip: Listener bind IP. / IP-адрес прослушивания.
        port: Host port. / Порт хоста.
        skip_containers: Do not report containerized apps. / Не выводить приложения в контейнерах.
        scan_home: Allow /home process binaries. / Разрешить бинарники процессов из /home.

    Returns:
        None. docker-proxy is handled as a container application. /
        None. docker-proxy обрабатывается как приложение контейнера.
    """

    proc = read_process(pid)
    if proc and is_docker_proxy_process(proc):
        if not skip_containers:
            add_docker_proxy_listener(inv, proc, bind_ip, port)
        return

    proc_tuple = processes.get(pid)
    if not proc_tuple:
        if not proc or should_ignore_process(proc) or (proc.exe and (should_skip_home_path(proc.exe, scan_home) or is_container_path(proc.exe))) or is_container_process(pid):
            return
        proc_tuple = identify_process(proc)
        processes[pid] = proc_tuple
    software, version, binary_path, details, is_packaged = proc_tuple
    conn = probe_connection_type(port, software, bind_ip) if proto == "tcp" else "unknown"
    inv.add_listener(software, version, binary_path, bind_ip, port, conn, "" if is_packaged else details)


def collect_listeners(
    inv: Inventory,
    processes: Dict[int, Tuple[str, str, str, str, bool]],
    skip_containers: bool = False,
    scan_home: bool = False,
) -> None:
    """Collect listening TCP/UDP ports and map them to software. / Собрать слушающие TCP/UDP порты и сопоставить с ПО.

    Args:
        inv: Inventory state to update. / Состояние инвентаризации.
        processes: Process identification map. / Карта идентификации процессов.
        skip_containers: Do not report containerized apps. / Не выводить приложения в контейнерах.
        scan_home: Allow /home process binaries. / Разрешить бинарники процессов из /home.

    Returns:
        None. Uses ss first, then /proc/net fallback. /
        None. Сначала использует ss, затем fallback через /proc/net.

    Notes:
        EN: `ss` provides process metadata directly. The `/proc/net` fallback
        resolves socket inodes back to PIDs through `/proc/<pid>/fd`.
        RU: `ss` сразу дает process metadata. Fallback через `/proc/net`
        сопоставляет inode сокетов с PID через `/proc/<pid>/fd`.
    """

    if command_exists("ss"):
        output = run_command(["ss", "-H", "-ltnup"], 10)
        if output:
            for line in output.splitlines():
                parts = line.split(maxsplit=5)
                if len(parts) < 5:
                    continue
                proto, local = parts[0], parts[4]
                bind_ip = bind_ip_from_address(local)
                port = port_from_address(local)
                if not port:
                    continue
                pids = extract_pids(parts[5] if len(parts) > 5 else "")
                for pid in pids:
                    add_listener_for_pid(inv, processes, pid, proto, bind_ip, port, skip_containers, scan_home)
            return

    socket_pids = collect_socket_pid_map()
    for path, proto in (("/proc/net/tcp", "tcp"), ("/proc/net/tcp6", "tcp"), ("/proc/net/udp", "udp"), ("/proc/net/udp6", "udp")):
        if not os.path.exists(path):
            continue
        for line in read_file(path).splitlines()[1:]:
            parts = line.split()
            if len(parts) < 10:
                continue
            if proto == "tcp" and parts[3] != "0A":
                continue
            bind_ip = proc_net_bind_ip(parts[1], proto)
            port = proc_net_port(parts[1])
            inode = parts[9]
            for pid in socket_pids.get(inode, set()):
                add_listener_for_pid(inv, processes, pid, proto, bind_ip, port, skip_containers, scan_home)


def candidate_binaries(selected: Sequence[str]) -> Set[str]:
    """Build filesystem-scan binary name candidates. / Построить список имен бинарников для scan ФС.

    Args:
        selected: User/default software names. / Имена ПО из фильтра или по умолчанию.

    Returns:
        Basenames to search for. / Имена файлов для поиска.
    """

    names = set(DEFAULT_SOFTWARE if not selected else selected)
    if "python" in names:
        names.update({"python2", "python3"})
    if "pip" in names:
        names.update({"pip2", "pip3"})
    if "victoria-metrics" in names:
        names.update({"victoriametrics", "vmagent", "vmalert", "vmalertmanager", "vmauth", "vminsert", "vmselect", "vmstorage", "vmbackup", "vmrestore", "vmctl"})
    if "ceph" in names:
        names.update({"ceph-mon", "ceph-mgr", "ceph-osd", "ceph-mds", "ceph-radosgw", "radosgw", "ceph-volume", "ceph-fuse", "cephfs-mirror", "ceph-exporter"})
    names.update(BINARY_TO_SOFTWARE.keys())
    names.update({
        "kc.sh", "consul", "ceph", "radosgw", "victoria-metrics", "victoriametrics",
        "vmagent", "vmalert", "vmalertmanager", "vmauth", "vminsert", "vmselect",
        "vmstorage", "vmbackup", "vmrestore", "vmctl",
    })
    return {name for name in names if name}


def iter_locate_candidates(binaries: Set[str]) -> Iterable[str]:
    """Yield candidates from locate database. / Вернуть кандидаты из базы locate.

    Args:
        binaries: Binary basenames. / Имена бинарников.

    Returns:
        Iterable of matching paths. / Итератор подходящих путей.
    """

    if not command_exists("locate"):
        return
    for binary in sorted(binaries):
        output = run_command(["locate", binary], 10)
        for line in output.splitlines():
            if Path(line).name == binary:
                yield line


def iter_find_candidates(binaries: Set[str], scan_home: bool = False) -> Iterable[str]:
    """Yield candidates by walking system roots. / Вернуть кандидаты обходом системных каталогов.

    Args:
        binaries: Binary basenames. / Имена бинарников.
        scan_home: Include /home in filesystem scan. / Включить /home в сканирование ФС.

    Returns:
        Iterable of matching paths, excluding /home, container paths, and
        network mount points. /
        Итератор путей, исключая /home, контейнерные пути и сетевые mount points.
    """

    roots = [*SCAN_ROOTS, "/home"] if scan_home else SCAN_ROOTS
    network_mounts = network_mount_points()
    for root in roots:
        if not os.path.isdir(root) or is_network_mount_path(root, network_mounts):
            continue
        for current_root, dirs, files in os.walk(root):
            if is_network_mount_path(current_root, network_mounts):
                dirs[:] = []
                continue
            dirs[:] = [
                item for item in dirs
                if not should_skip_home_path(os.path.join(current_root, item), scan_home)
                and not is_container_path(os.path.join(current_root, item))
                and not is_network_mount_path(os.path.join(current_root, item), network_mounts)
            ]
            for file_name in files:
                if file_name in binaries:
                    yield os.path.join(current_root, file_name)


def collect_filesystem(inv: Inventory, selected: Sequence[str], scan_home: bool = False) -> None:
    """Discover unmanaged binaries via locate/find. / Найти непакетные бинарники через locate/find.

    Args:
        inv: Inventory state to update. / Состояние инвентаризации.
        selected: Software names to search for. / Имена ПО для поиска.
        scan_home: Include /home in filesystem scan. / Включить /home в сканирование ФС.

    Returns:
        None. Package-owned files are skipped; unmanaged paths are added. /
        None. Файлы из пакетов пропускаются, непакетные пути добавляются.

    Limitations:
        EN: Only executable files under known roots are checked; version probing
        may execute binaries with safe version flags and can still return unknown.
        RU: Проверяются только executable files в известных корнях; version
        probing запускает binaries с безопасными version flags и все равно может
        вернуть unknown.
    """

    binaries = candidate_binaries(selected)
    seen: Set[str] = set()
    # EN: locate may be stale, so combine it with a bounded direct walk.
    # RU: база locate может устареть, поэтому добавляем ограниченный прямой обход.
    sources = list(iter_locate_candidates(binaries) or [])
    sources.extend(iter_find_candidates(binaries, scan_home=scan_home))
    network_mounts = network_mount_points()
    for path in sources:
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        if (
            should_skip_home_path(real, scan_home)
            or is_container_path(real)
            or is_network_mount_path(real, network_mounts)
            or not os.path.isfile(real)
            or not os.access(real, os.X_OK)
        ):
            continue
        package = package_for_path(real)
        if package:
            continue
        software = software_from_path_or_name(real)
        if software == "ansible" and Path(real).name != "ansible":
            continue
        if software == "java" and Path(real).name != "java":
            continue
        version = probe_version(real, software) or "unknown"
        details = append_detail("source=filesystem", virtualenv_detail(real))
        inv.add_unmanaged(software, version, real, details)


def os_release_value(key: str) -> str:
    """Read one value from /etc/os-release. / Прочитать значение из /etc/os-release.

    Args:
        key: os-release key. / Ключ os-release.

    Returns:
        Unquoted value or empty string. / Значение без кавычек или пустая строка.
    """

    for line in read_file("/etc/os-release").splitlines():
        if line.startswith(key + "="):
            value = line.split("=", 1)[1].strip()
            return value.strip('"')
    return ""


def short_os_name() -> str:
    """Return short OS code from /etc/os-release. / Вернуть краткий код ОС.

    Returns:
        Compact OS family code used in the CSV `os` column. /
        Короткий код семейства ОС для CSV-колонки `os`.
    """

    pretty = os_release_value("PRETTY_NAME")
    name = os_release_value("NAME")
    os_id = os_release_value("ID")
    id_like = os_release_value("ID_LIKE")
    version = os_release_value("VERSION")
    variant = os_release_value("VARIANT")
    edition = os_release_value("EDITION")
    codename = os_release_value("VERSION_CODENAME")
    text = " ".join((pretty, name, os_id, id_like, version, variant, edition, codename)).lower()

    if "astra" in text:
        if "орел" in text or "orel" in text:
            return "AstO"
        if "воронеж" in text or "voronezh" in text:
            return "AstB"
        if "смоленск" in text or "smolensk" in text:
            return "AstC"
        return "Ast"
    if any(marker in text for marker in ("red os", "redos", "ред ос")):
        if any(marker in text for marker in ("certified", "сертифицирован", "cert")):
            return "RedC"
        return "RedS"
    if any(marker in text for marker in ("alt linux", "basealt", "альт")):
        if any(marker in text for marker in ("certified", "сертифицирован", "cert")):
            return "AltC"
        return "AltS"
    if "ubuntu" in text:
        return "Ubn"
    if "debian" in text:
        return "deb"
    if "oracle linux" in text or os_id == "ol":
        return "Ol"
    if "fedora" in text:
        return "Fed"
    if any(marker in text for marker in ("red hat", "redhat", "rhel")):
        return "Rht"
    return "nd"


def inferred_os_edition(text: str) -> str:
    """Infer Russian OS edition when EDITION is absent. / Определить редакцию российской ОС при отсутствии EDITION.

    Args:
        text: Combined os-release fields. / Объединенные поля os-release.

    Returns:
        Edition suffix or empty string for non-Russian OS. /
        Суффикс редакции или пустая строка для нероссийских ОС.
    """

    lower = text.lower()
    is_ru = any(marker in lower for marker in ("astra", "red os", "ред ос", "rosa", "роса", "alt linux", "альт", "basealt", "calculate linux"))
    if not is_ru:
        return ""
    if any(marker in lower for marker in ("common edition", "community", "несертифицирован")):
        return "NotCertified"
    if any(marker in lower for marker in ("special edition", "certified", "сертифицирован", "смоленск", "воронеж", "орел", "orel", "муром", "murom")):
        return "Certified"
    return "UnknownEdition"


def cpu_count() -> str:
    """Return logical CPU count. / Вернуть количество логических CPU.

    Returns:
        CPU count as text, or empty string when unknown. /
        Количество CPU строкой или пустую строку, если определить не удалось.
    """

    processors = re.findall(r"^processor\s*:", read_file("/proc/cpuinfo"), flags=re.MULTILINE)
    if processors:
        return str(len(processors))
    count = os.cpu_count()
    return str(count) if count else ""


def ram_mb() -> str:
    """Return total RAM in MB with suffix. / Вернуть общий объем RAM в MB с суффиксом.

    Returns:
        RAM size like 32768MB, or empty string when unknown. /
        Размер RAM вида 32768MB или пустую строку, если определить не удалось.
    """

    for line in read_file("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return f"{int(parts[1]) // 1024}MB"
    return ""


def disk_size_gb() -> str:
    """Return total block-device capacity in GB with suffix. / Вернуть суммарный размер block devices в GB с суффиксом.

    Returns:
        Disk size like 512GB, or empty string when unknown. /
        Размер дисков вида 512GB или пустую строку, если определить не удалось.
    """

    total_bytes = 0
    # EN: Virtual and removable pseudo devices are skipped to keep host capacity stable.
    # RU: Виртуальные и съемные pseudo devices пропускаются для стабильной емкости хоста.
    skip_prefixes = ("loop", "ram", "zram", "dm-", "sr", "fd")
    sys_block = Path("/sys/block")
    if not sys_block.is_dir():
        return ""
    for device in sys_block.iterdir():
        name = device.name
        if name.startswith(skip_prefixes):
            continue
        size_text = read_file(str(device / "size")).strip()
        if size_text.isdigit():
            total_bytes += int(size_text) * 512
    if total_bytes <= 0:
        return ""
    return f"{round(total_bytes / (1024 ** 3))}GB"


def host_type_detail() -> str:
    """Detect whether the host is virtual or physical. / Определить, виртуальный хост или физический.

    Returns:
        Detail value with host_type=virtual or host_type=physical. /
        Значение details с host_type=virtual или host_type=physical.
    """

    virt = ""
    if command_exists("systemd-detect-virt"):
        virt = run_command(["systemd-detect-virt"], 3).strip().splitlines()
        virt = virt[0].strip().lower() if virt else ""
    if virt and virt != "none":
        return f"host_type=virtual,virt={virt}"

    dmi_text = " ".join(
        read_file(path)
        for path in (
            "/sys/class/dmi/id/product_name",
            "/sys/class/dmi/id/sys_vendor",
            "/sys/class/dmi/id/board_vendor",
        )
    ).lower()
    virtual_markers = (
        "kvm", "qemu", "vmware", "virtualbox", "hyper-v", "xen",
        "bochs", "parallels", "bhyve", "openstack", "rhev", "ovirt",
        "virtual machine", "virtual",
    )
    if any(marker in dmi_text for marker in virtual_markers):
        return "host_type=virtual"
    return "host_type=physical"


def opsys_row() -> Row:
    """Build the synthetic operating-system row. / Собрать синтетическую строку ОС.

    Returns:
        Row with OS version and host resources. / Row с версией ОС и ресурсами хоста.

    Notes:
        EN: Exporter change tracking treats this row as host-level data, not as
        OSS software.
        RU: Exporter change tracking трактует эту строку как host-level данные,
        а не как OSS software.
    """

    pretty = os_release_value("PRETTY_NAME")
    name = os_release_value("NAME") or pretty or "unknown"
    version = pretty or " ".join(part for part in (name, os_release_value("VERSION")) if part) or os_release_value("VERSION_ID") or "unknown"
    edition = os_release_value("EDITION")
    if not edition:
        source = f"{pretty} {name} {os_release_value('VARIANT')} {os_release_value('VERSION_CODENAME')}"
        edition = inferred_os_edition(source)
    if edition:
        version = append_version_suffix(version, edition)
    return Row("opsys", version, cpu_count(), "na", ram_mb(), disk_size_gb(), "na", host_type_detail())


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse CLI arguments. / Разобрать аргументы командной строки.

    Args:
        argv: Command-line arguments without program name. / Аргументы без имени программы.

    Returns:
        Parsed argparse namespace. / Объект argparse Namespace.
    """

    parser = argparse.ArgumentParser(description="Collect installed and listening OSS/server software inventory.")
    parser.add_argument("--software", help="comma-separated package/name filter, overrides the default list")
    parser.add_argument("--no-header", action="store_true", help="do not print the header row")
    parser.add_argument("--no-filesystem-scan", action="store_true", help="disable locate/find binary discovery")
    parser.add_argument("--skip-containers", action="store_true", help="do not report applications running in containers")
    parser.add_argument("--skip-port", action="store_true", help="do not collect listening ports")
    parser.add_argument("--scan-home", action="store_true", help="include /home paths in process and filesystem discovery")
    parser.add_argument("--is", dest="is_value", default="nd", help="value for the output informsys column")
    parser.add_argument("--env", default="nd", help="value for the output env column")
    parser.add_argument("--group", default="nd", help="value for the output group column")
    parser.add_argument("--nodename", default=socket.gethostname(), help="value for the output nodename column")
    return parser.parse_args(argv)


def collect_inventory_rows(
    software: Optional[Sequence[str]] = None,
    skip_containers: bool = False,
    skip_filesystem: bool = False,
    skip_port: bool = False,
    scan_home: bool = False,
) -> List[Row]:
    """Collect inventory rows. / Собрать строки инвентаризации.

    Args:
        software: Software subset, or None for defaults. / Подмножество ПО или None для списка по умолчанию.
        skip_containers: Skip containerized apps. / Пропустить приложения в контейнерах.
        skip_filesystem: Skip filesystem scanning. / Не сканировать файловую систему.
        skip_port: Skip listening-port collection. / Не собирать прослушиваемые порты.
        scan_home: Include /home paths. / Включить пути из /home.

    Returns:
        Inventory rows without header. / Строки инвентаризации без заголовка.

    Collection order:
        EN: package manager -> process table -> listening ports -> filesystem
        discovery -> synthetic `opsys` row prepended to the final output.
        RU: пакетный менеджер -> process table -> слушающие порты -> discovery
        по файловой системе -> синтетическая строка `opsys` в начале вывода.
    """

    selected = [item.strip() for item in software if item and item.strip()] if software else DEFAULT_SOFTWARE
    inv = Inventory(selected)

    # EN/RU: The order below is intentional: later sources enrich earlier records.
    collect_packages(inv)
    processes = collect_processes(inv, scan_home=scan_home)
    if not skip_port:
        collect_listeners(inv, processes, skip_containers=skip_containers, scan_home=scan_home)
    if not skip_filesystem:
        collect_filesystem(inv, selected, scan_home=scan_home)

    rows = [opsys_row()]
    rows.extend(inv.output_rows())
    return rows


def collect_inventory_lines(
    software: Optional[Sequence[str]] = None,
    no_headers: bool = False,
    skip_containers: bool = False,
    skip_filesystem: bool = False,
    skip_port: bool = False,
    scan_home: bool = False,
    scan_time: Optional[str] = None,
    inventory_is: str = "nd",
    env: str = "nd",
    group: str = "nd",
    nodename: str = "nd",
) -> List[str]:
    """Collect inventory and format it as output lines. / Собрать инвентаризацию и вернуть строки вывода.

    Args:
        software: Software subset, or None for defaults. / Подмножество ПО или None для списка по умолчанию.
        no_headers: Omit header line. / Не включать заголовок.
        skip_containers: Skip containerized apps. / Пропустить приложения в контейнерах.
        skip_filesystem: Skip filesystem scanning. / Не сканировать файловую систему.
        skip_port: Skip listening-port collection. / Не собирать прослушиваемые порты.
        scan_home: Include /home paths. / Включить пути из /home.
        scan_time: Preformatted scan time, or None for current time. /
            Готовое время сканирования или None для текущего времени.
        inventory_is: Value for the output informsys column. / Значение для колонки informsys.
        env: Value for the output env column. / Значение для колонки env.
        group: Value for the output group column. / Значение для колонки group.
        nodename: Value for the output nodename column. / Значение для колонки nodename.

    Returns:
        Semicolon-separated output lines. / Строки с разделителем `;`.
    """

    timestamp = scan_time or current_scan_time()
    os_name = short_os_name()
    lines: List[str] = []
    if not no_headers:
        lines.append(header_line())
    for row in collect_inventory_rows(
        software=software,
        skip_containers=skip_containers,
        skip_filesystem=skip_filesystem,
        skip_port=skip_port,
        scan_home=scan_home,
    ):
        lines.append(
            row_to_line(
                row,
                timestamp,
                inventory_is=inventory_is,
                env=env,
                group=group,
                nodename=nodename,
                os_name=os_name,
            )
        )
    return lines


def main(argv: Sequence[str]) -> int:
    """Run the inventory collection pipeline. / Выполнить pipeline инвентаризации.

    Args:
        argv: Command-line arguments without program name. / Аргументы без имени программы.

    Returns:
        Process exit code. / Код завершения процесса.
    """

    args = parse_args(argv)
    selected = [item.strip() for item in args.software.split(",") if item.strip()] if args.software else None
    for line in collect_inventory_lines(
        software=selected,
        no_headers=args.no_header,
        skip_containers=args.skip_containers,
        skip_filesystem=args.no_filesystem_scan,
        skip_port=args.skip_port,
        scan_home=args.scan_home,
        inventory_is=args.is_value,
        env=args.env,
        group=args.group,
        nodename=args.nodename,
    ):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
