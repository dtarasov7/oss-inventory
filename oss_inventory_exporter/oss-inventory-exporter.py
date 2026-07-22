#!/usr/bin/env python3
"""HTTP exporter for OSS inventory Prometheus metrics.

RU: Запускает локальный scanner, хранит disk/in-memory cache и отдает
Prometheus metrics вместе с метриками отслеживания изменений.
"""

import argparse
import csv
import hashlib
import io
import json
import logging
import os
import re
import signal
import socket
import ssl
import sys
import tempfile
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(SCRIPT_DIR.parent))

try:
    from oss_inventory_scanner.oss_inventory import collect_inventory_lines, current_scan_time
except ImportError as exc:
    try:
        from module_utils.oss_inventory import collect_inventory_lines, current_scan_time
    except ImportError:
        raise SystemExit(f"cannot import oss_inventory_scanner.oss_inventory: {exc}")

try:
    from oss_inventory_scanner.prometheus import (
        read_csv_samples,
        render_metric,
        newest_samples,
        validate_metric_name,
        labels_to_text,
    )
except ImportError as exc:
    try:
        from oss_csv_to_prom import (
            read_csv_samples,
            render_metric,
            newest_samples,
            validate_metric_name,
            labels_to_text,
        )
    except ImportError:
        raise SystemExit(f"cannot import oss_inventory_scanner.prometheus helpers: {exc}")


DEFAULT_SCAN_INTERVAL_SECONDS = 86400
DEFAULT_METRIC_NAME = "oss_version_and_port"
DEFAULT_SHORT_METRIC_NAME = "oss_version"
FULL_HELP = "OSS inventory rows exported from collect_oss_version CSV files."
SHORT_HELP = "OSS inventory rows without binpath, bindip, details, port, and tls labels."
INTERNAL_METRIC_PREFIX = "oss_inventory"
HASH_MASK_53BIT = (1 << 53) - 1


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse command line arguments. / Разобрать аргументы командной строки.

    Args:
        argv: Command-line arguments without program name. /
            Аргументы командной строки без имени программы.

    Returns:
        Parsed argparse namespace. / Объект argparse Namespace.

    Raises:
        SystemExit: argparse exits on invalid options. /
            argparse завершает процесс при некорректных опциях.
    """

    parser = argparse.ArgumentParser(description="Serve OSS inventory as Prometheus metrics.")
    parser.add_argument("--bind-ip", default="0.0.0.0", help="IP address to bind, default: 0.0.0.0")
    parser.add_argument("--port", type=int, default=9118, help="TCP port to listen on, default: 9118")
    parser.add_argument("--scheme", choices=("http", "https"), default="http", help="listen mode, default: http")
    parser.add_argument("--tls-cert-file", help="TLS certificate file for https mode")
    parser.add_argument("--tls-key-file", help="TLS private key file for https mode")
    parser.add_argument(
        "--scan-interval",
        type=int,
        default=DEFAULT_SCAN_INTERVAL_SECONDS,
        help="scan interval in seconds, default: 86400",
    )
    parser.add_argument(
        "--cache-csv",
        default="/var/lib/oss-inventory-exporter/oss-inventory.csv",
        help="path to the CSV cache file",
    )
    parser.add_argument(
        "--cache-prom",
        default="/var/lib/oss-inventory-exporter/oss-inventory.prom",
        help="path to the Prometheus metrics cache file",
    )
    parser.add_argument(
        "--state-json",
        default="/var/lib/oss-inventory-exporter/state.json",
        help="path to the change tracking state file",
    )
    parser.add_argument("--metric-name", default=DEFAULT_METRIC_NAME, help="full metric name")
    parser.add_argument("--short-metric-name", default=DEFAULT_SHORT_METRIC_NAME, help="short metric name")
    parser.add_argument("--software", help="comma-separated software filter")
    parser.add_argument("--skip-containers", action="store_true", help="do not report applications running in containers")
    parser.add_argument("--no-filesystem-scan", action="store_true", help="disable filesystem binary discovery")
    parser.add_argument("--skip-port", action="store_true", help="do not collect listening ports")
    parser.add_argument("--scan-home", action="store_true", help="include /home paths in discovery")
    parser.add_argument("--is", dest="is_value", default="nd", help="value for the is label and informsys CSV column")
    parser.add_argument("--env", default="nd", help="value for the env label")
    parser.add_argument("--group", default="nd", help="value for the group label")
    parser.add_argument("--nodename", default=socket.gethostname(), help="value for the nodename label")
    parser.add_argument("--log-level", default="INFO", help="Python logging level, default: INFO")
    parser.add_argument("--once", action="store_true", help="run one scan, write caches, and exit")
    args = parser.parse_args(argv)

    if args.scan_interval < 1:
        parser.error("--scan-interval must be greater than zero")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be in range 1..65535")
    if args.scheme == "https" and (not args.tls_cert_file or not args.tls_key_file):
        parser.error("--tls-cert-file and --tls-key-file are required for https")
    return args


def selected_software(value: Optional[str]) -> Optional[List[str]]:
    """Return a normalized software filter. / Вернуть нормализованный фильтр ПО.

    Args:
        value: Comma-separated software names or None. /
            Список ПО через запятую или None.

    Returns:
        List of non-empty names, or None when no filter was provided. /
        Список непустых имен или None, если фильтр не задан.
    """

    if not value:
        return None
    return [item.strip() for item in value.split(",") if item.strip()]


def atomic_write_text(path: Path, text: str, mode: int = 0o644) -> None:
    """Write a text file atomically in UTF-8. / Атомарно записать UTF-8 текст.

    Args:
        path: Destination file path. / Путь целевого файла.
        text: File content. / Содержимое файла.
        mode: File mode applied to the temporary file before replace. /
            Права временного файла перед заменой.

    Returns:
        None. / None.

    Raises:
        OSError: Parent directory or file replacement failed. /
            Ошибка создания каталога или замены файла.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent), text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as tmp_file:
            tmp_file.write(text)
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def render_prometheus_cache(csv_path: Path, metric_name: str, short_metric_name: str) -> str:
    """Render Prometheus text from the CSV cache. / Сформировать Prometheus text из CSV cache.

    Args:
        csv_path: Path to a scanner CSV file. / Путь к CSV-файлу scanner-а.
        metric_name: Full metric family name. / Имя полной metric family.
        short_metric_name: Short metric family name. / Имя краткой metric family.

    Returns:
        Prometheus text exposition for current inventory rows. /
        Prometheus text exposition для текущих строк инвентаризации.

    Raises:
        ValueError: CSV has invalid headers or timestamps. /
            CSV содержит некорректные заголовки или timestamp.
    """

    full_samples, short_samples = read_csv_samples(csv_path)
    output_lines: List[str] = []
    output_lines.extend(render_metric(metric_name, FULL_HELP, newest_samples(full_samples)))
    output_lines.append("")
    output_lines.extend(render_metric(short_metric_name, SHORT_HELP, newest_samples(short_samples)))
    return "\n".join(output_lines) + "\n"


def atomic_write_json(path: Path, data: object, mode: int = 0o644) -> None:
    """Write a JSON file atomically in UTF-8. / Атомарно записать JSON в UTF-8.

    Args:
        path: Destination file path. / Путь целевого файла.
        data: JSON-serializable value. / Значение, сериализуемое в JSON.
        mode: File mode. / Права файла.

    Returns:
        None. / None.

    Raises:
        TypeError: Data is not JSON-serializable. / Данные не сериализуются в JSON.
        OSError: File write failed. / Ошибка записи файла.
    """

    text = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    atomic_write_text(path, text, mode=mode)


def metric_line(metric_name: str, labels: Iterable[Tuple[str, object]], value: object) -> str:
    """Render one Prometheus sample line. / Сформировать одну строку Prometheus sample.

    Args:
        metric_name: Metric family name. / Имя metric family.
        labels: Label name/value pairs. / Пары имя/значение label.
        value: Sample value. / Значение sample.

    Returns:
        Text exposition line with escaped labels. /
        Строка text exposition с экранированными labels.
    """

    return f"{metric_name}{{{labels_to_text(tuple((name, str(label_value)) for name, label_value in labels))}}} {value}"


def stable_hash_53(data: object) -> int:
    """Return a stable Prometheus-safe hash. / Вернуть стабильный hash, безопасный для Prometheus.

    Args:
        data: JSON-serializable fingerprint input. /
            Данные fingerprint, сериализуемые в JSON.

    Returns:
        Integer truncated to 53 bits so IEEE-754 float storage is exact. /
        Целое число до 53 bit, точно представимое в IEEE-754 float.
    """

    payload = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return int(hashlib.sha256(payload).hexdigest()[:16], 16) & HASH_MASK_53BIT


def parse_number(value: str) -> float:
    """Parse a number from scanner fields. / Разобрать число из поля scanner-а.

    Args:
        value: Text such as 7935MB or 50GB. / Текст вида 7935MB или 50GB.

    Returns:
        Parsed float, or 0.0 when no number exists. /
        Число float или 0.0, если числа нет.
    """

    match = re.search(r"-?\d+(?:\.\d+)?", value or "")
    return float(match.group(0)) if match else 0.0


def split_details(details: str) -> Dict[str, str]:
    """Parse comma-separated key=value details. / Разобрать details формата key=value.

    Args:
        details: Comma-separated scanner details. / Details scanner-а через запятую.

    Returns:
        Mapping of parsed keys to values. / Словарь разобранных ключей и значений.
    """

    result: Dict[str, str] = {}
    for item in (details or "").split(","):
        if "=" in item:
            key, value = item.split("=", 1)
            result[key.strip()] = value.strip()
    return result


def csv_rows_from_lines(lines: Sequence[str]) -> List[Dict[str, str]]:
    """Parse scanner CSV lines into dictionaries. / Разобрать CSV lines scanner-а.

    Args:
        lines: Scanner output lines including header. / Строки вывода scanner-а с заголовком.

    Returns:
        Non-empty CSV rows as dictionaries. / Непустые строки CSV в виде словарей.
    """

    csv_text = "\n".join(lines) + "\n"
    reader = csv.DictReader(io.StringIO(csv_text), delimiter=";")
    return [
        {str(key): value or "" for key, value in row.items() if key is not None}
        for row in reader
        if row and any((value or "").strip() for value in row.values())
    ]


def snapshot_from_rows(rows: Sequence[Dict[str, str]], args: argparse.Namespace, timestamp: int) -> Dict[str, object]:
    """Build normalized software and host snapshots. / Собрать нормализованные snapshots ПО и хоста.

    Args:
        rows: Parsed scanner CSV rows. / Разобранные CSV-строки scanner-а.
        args: Runtime settings with default labels. / Runtime-настройки с labels по умолчанию.
        timestamp: Unix timestamp of the snapshot update. / Unix timestamp обновления snapshot.

    Returns:
        Snapshot with labels, software map, host map, and 53-bit fingerprints. /
        Snapshot с labels, картой ПО, картой хоста и 53-bit fingerprints.

    Notes:
        EN: The synthetic `opsys` row is excluded from software identity and
        converted into host-level fields.
        RU: Синтетическая строка `opsys` исключается из identity ПО и
        преобразуется в host-level поля.
    """

    first_row = rows[0] if rows else {}
    labels = {
        "nodename": first_row.get("nodename") or args.nodename,
        "env": first_row.get("env") or args.env,
        "is": first_row.get("informsys") or args.is_value,
        "group": first_row.get("group") or args.group,
    }

    software: Dict[str, Dict[str, str]] = {}
    host: Dict[str, str] = {
        "os": first_row.get("os", ""),
        "os_version": "",
        "cpu_cores": "0",
        "ram_mb": "0",
        "disk_gb": "0",
        "host_type": "",
        "virt": "",
    }

    for row in rows:
        appname = row.get("appname", "")
        if appname == "opsys":
            details = split_details(row.get("details", ""))
            host = {
                "os": row.get("os", ""),
                "os_version": row.get("version", ""),
                "cpu_cores": str(int(parse_number(row.get("binpath", "")))),
                "ram_mb": str(int(parse_number(row.get("port", "")))),
                "disk_gb": str(int(parse_number(row.get("tls", "")))),
                "host_type": details.get("host_type", ""),
                "virt": details.get("virt", ""),
            }
            continue
        if not appname:
            continue
        binpath = row.get("binpath", "")
        key = "\x1f".join((appname, binpath))
        software[key] = {
            "appname": appname,
            "binpath": binpath,
            "version": row.get("version", ""),
            "run": row.get("run", ""),
            "details": row.get("details", ""),
        }

    # EN: Software identity is stable across scan time changes and includes binpath.
    # RU: Идентичность ПО стабильна при смене времени scan и включает binpath.
    software_fingerprint_input = [
        (item["appname"], item["version"], item["binpath"])
        for item in sorted(software.values(), key=lambda entry: (entry["appname"], entry["binpath"]))
    ]
    # EN: Host fingerprint intentionally comes from opsys-derived fields only.
    # RU: Host fingerprint намеренно строится только из полей, полученных из opsys.
    host_fingerprint_input = [
        host.get("os", ""),
        host.get("os_version", ""),
        host.get("cpu_cores", "0"),
        host.get("ram_mb", "0"),
        host.get("disk_gb", "0"),
        host.get("host_type", ""),
        host.get("virt", ""),
    ]

    return {
        "version": 1,
        "updated_at": timestamp,
        "labels": labels,
        "software": software,
        "host": host,
        "software_fingerprint": stable_hash_53(software_fingerprint_input),
        "host_fingerprint": stable_hash_53(host_fingerprint_input),
    }


def load_json_file(path: Path) -> Dict[str, object]:
    """Load a JSON object from disk. / Загрузить JSON-объект с диска.

    Args:
        path: JSON file path. / Путь JSON-файла.

    Returns:
        Parsed dictionary, or empty dict when the file is absent/invalid. /
        Разобранный словарь или пустой словарь, если файла нет или он некорректен.

    Error handling:
        EN: Invalid state is logged and treated as an empty baseline.
        RU: Некорректное состояние логируется и считается пустым baseline.
    """

    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logging.warning("Cannot read JSON state %s: %s", path, exc)
        return {}
    return data if isinstance(data, dict) else {}


def base_labels_from_snapshot(snapshot: Dict[str, object], args: argparse.Namespace) -> List[Tuple[str, str]]:
    """Return base labels for exporter-owned metrics. / Вернуть базовые labels exporter-а.

    Args:
        snapshot: Current normalized snapshot. / Текущий нормализованный snapshot.
        args: Runtime settings used as fallback when snapshot is empty. /
            Runtime-настройки как fallback при пустом snapshot.

    Returns:
        Ordered labels: nodename, env, is, group. /
        Упорядоченные labels: nodename, env, is, group.
    """

    labels = snapshot.get("labels") if isinstance(snapshot.get("labels"), dict) else {}
    return [
        ("nodename", str(labels.get("nodename") or args.nodename)),
        ("env", str(labels.get("env") or args.env)),
        ("is", str(labels.get("is") or args.is_value)),
        ("group", str(labels.get("group") or args.group)),
    ]


def previous_change_map(snapshot: Dict[str, object], key: str) -> Dict[str, Dict[str, object]]:
    """Return a sanitized last-change map from a state snapshot. / Вернуть очищенную карту last-change.

    Args:
        snapshot: Previous state snapshot. / Предыдущий state snapshot.
        key: State key to read. / Ключ state для чтения.

    Returns:
        Mapping of identity key to change record dictionaries. /
        Словарь identity key -> change record.
    """

    value = snapshot.get(key)
    if not isinstance(value, dict):
        return {}
    return {str(item_key): item_value for item_key, item_value in value.items() if isinstance(item_value, dict)}


def change_record(timestamp: int, labels: Dict[str, str]) -> Dict[str, object]:
    """Build a last-change state record. / Построить запись состояния last-change.

    Args:
        timestamp: Scan timestamp where the change was first observed. /
            Timestamp scan, на котором изменение впервые обнаружено.
        labels: Change-specific Prometheus labels. / Labels изменения для Prometheus.

    Returns:
        Record with timestamp and labels. / Запись с timestamp и labels.
    """

    return {"change_timestamp": timestamp, "labels": labels}


def update_change_state(previous: Dict[str, object], current: Dict[str, object], timestamp: int) -> Dict[str, object]:
    """Update last-change records in the current snapshot. / Обновить last-change записи в текущем snapshot.

    Args:
        previous: Previous state.json snapshot, or empty dict. /
            Предыдущий snapshot из state.json или пустой словарь.
        current: Current normalized snapshot. / Текущий нормализованный snapshot.
        timestamp: Current scan Unix timestamp. / Unix timestamp текущего scan.

    Returns:
        Current snapshot with `software_last_changes` and `host_last_changes`. /
        Текущий snapshot с `software_last_changes` и `host_last_changes`.

    Notes:
        EN: First run creates a baseline and emits no last-change metrics. Removed
        software remains tracked as current state `absent` until the same
        `(appname, binpath)` appears again.
        RU: Первый запуск создает baseline и не отдает last-change metrics. Удаленное
        ПО остается отслеживаемым как текущее состояние `absent`, пока тот же
        `(appname, binpath)` не появится снова.
    """

    previous_software = previous.get("software") if isinstance(previous.get("software"), dict) else {}
    current_software = current.get("software") if isinstance(current.get("software"), dict) else {}
    previous_host = previous.get("host") if isinstance(previous.get("host"), dict) else {}
    current_host = current.get("host") if isinstance(current.get("host"), dict) else {}
    old_software_changes = previous_change_map(previous, "software_last_changes")
    old_host_changes = previous_change_map(previous, "host_last_changes")
    software_changes: Dict[str, Dict[str, object]] = {}
    host_changes: Dict[str, Dict[str, object]] = {}

    for key in sorted(set(previous_software) | set(current_software) | set(old_software_changes)):
        old_item = previous_software.get(key)
        new_item = current_software.get(key)
        if old_item is None and new_item is None:
            if key in old_software_changes:
                software_changes[key] = old_software_changes[key]
            continue
        if old_item is None and isinstance(new_item, dict):
            if previous:
                software_changes[key] = change_record(
                    timestamp,
                    {
                        "change_scope": "software",
                        "change_type": "added",
                        "appname": str(new_item.get("appname", "")),
                        "binpath": str(new_item.get("binpath", "")),
                        "previous_version": "absent",
                        "current_version": str(new_item.get("version", "")),
                    },
                )
            elif key in old_software_changes:
                software_changes[key] = old_software_changes[key]
            continue
        if new_item is None and isinstance(old_item, dict):
            software_changes[key] = change_record(
                timestamp,
                {
                    "change_scope": "software",
                    "change_type": "removed",
                    "appname": str(old_item.get("appname", "")),
                    "binpath": str(old_item.get("binpath", "")),
                    "previous_version": str(old_item.get("version", "")),
                    "current_version": "absent",
                },
            )
            continue
        if isinstance(old_item, dict) and isinstance(new_item, dict) and old_item.get("version") != new_item.get("version"):
            software_changes[key] = change_record(
                timestamp,
                {
                    "change_scope": "software",
                    "change_type": "version_changed",
                    "appname": str(new_item.get("appname", "")),
                    "binpath": str(new_item.get("binpath", "")),
                    "previous_version": str(old_item.get("version", "")),
                    "current_version": str(new_item.get("version", "")),
                },
            )
        elif key in old_software_changes:
            software_changes[key] = old_software_changes[key]

    host_fields = ("os", "os_version", "cpu_cores", "ram_mb", "disk_gb", "host_type", "virt")
    for field in host_fields:
        old_value = str(previous_host.get(field, "")) if previous_host else ""
        new_value = str(current_host.get(field, ""))
        if previous and old_value != new_value:
            host_changes[field] = change_record(
                timestamp,
                {
                    "change_scope": "host",
                    "change_type": "host_changed",
                    "field": field,
                    "previous_value": old_value or "absent",
                    "current_value": new_value or "absent",
                },
            )
        elif field in old_host_changes:
            host_changes[field] = old_host_changes[field]

    current["software_last_changes"] = software_changes
    current["host_last_changes"] = host_changes
    return current


def inventory_row_count(lines: Sequence[str]) -> int:
    """Return inventory row count. / Вернуть количество строк инвентаризации.

    Args:
        lines: Scanner output lines. / Строки вывода scanner-а.

    Returns:
        Number of data rows excluding the CSV header. /
        Количество строк данных без CSV-заголовка.
    """

    if not lines:
        return 0
    return max(len(lines) - 1, 0)


def inventory_app_count(lines: Sequence[str]) -> int:
    """Return unique app count. / Вернуть количество уникальных приложений.

    Args:
        lines: Scanner output lines. / Строки вывода scanner-а.

    Returns:
        Unique app names excluding the synthetic `opsys` row. /
        Уникальные app names без синтетической строки `opsys`.
    """

    apps = set()
    for line in lines[1:]:
        fields = line.split(";")
        if len(fields) > 2 and fields[2] and fields[2] != "opsys":
            apps.add(fields[2])
    return len(apps)


class InventoryCache:
    """Thread-safe metrics cache backed by disk files. / Потокобезопасный cache metrics.

    Args:
        args: Parsed exporter configuration. / Разобранная конфигурация exporter-а.

    Attributes:
        metrics_text: Last successful inventory metrics cache. /
            Последний успешный cache inventory metrics.
        current_snapshot: Normalized state used for change tracking metrics. /
            Нормализованное состояние для change tracking metrics.
    """

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.csv_path = Path(args.cache_csv)
        self.prom_path = Path(args.cache_prom)
        self.state_path = Path(args.state_json)
        self.lock = threading.RLock()
        self.metrics_text = ""
        self.last_error = ""
        self.last_success = 0.0
        self.last_scan_duration = 0.0
        self.last_scan_success = 0
        self.rows_seen = 0
        self.apps_seen = 0
        self.scan_errors = 0
        self.current_snapshot: Dict[str, object] = {}

    def load_from_disk(self) -> bool:
        """Load existing disk caches into memory. / Загрузить существующие disk caches в память.

        Returns:
            True when cache was loaded, False when missing or unreadable. /
            True, если cache загружен; False, если отсутствует или не читается.

        Error handling:
            EN: Read failures are logged and the exporter waits for a fresh scan.
            RU: Ошибки чтения логируются, exporter ждет свежий scan.
        """

        if not self.prom_path.exists():
            return False
        try:
            text = self.prom_path.read_text(encoding="utf-8")
        except OSError as exc:
            logging.warning("Cannot read metrics cache %s: %s", self.prom_path, exc)
            return False
        with self.lock:
            self.metrics_text = text
            self.last_error = ""
            self.last_success = self.prom_path.stat().st_mtime
            self.current_snapshot = load_json_file(self.state_path)
        logging.info("Loaded metrics cache from %s", self.prom_path)
        return True

    def scan(self) -> None:
        """Collect inventory and refresh all caches. / Собрать inventory и обновить все caches.

        Returns:
            None. / None.

        Raises:
            Exception: Scanner, CSV rendering, or disk writes can fail. /
                Scanner, CSV rendering или запись на диск могут завершиться ошибкой.

        Side effects:
            EN: Writes CSV, Prometheus cache, and state.json.
            RU: Записывает CSV, Prometheus cache и state.json.
        """

        started_at = time.time()
        logging.info("Starting OSS inventory scan")
        scan_time = current_scan_time()
        lines = collect_inventory_lines(
            software=selected_software(self.args.software),
            no_headers=False,
            skip_containers=self.args.skip_containers,
            skip_filesystem=self.args.no_filesystem_scan,
            skip_port=self.args.skip_port,
            scan_home=self.args.scan_home,
            scan_time=scan_time,
            inventory_is=self.args.is_value,
            env=self.args.env,
            group=self.args.group,
            nodename=self.args.nodename,
        )
        csv_text = "\n".join(lines) + "\n"
        row_count = inventory_row_count(lines)
        app_count = inventory_app_count(lines)
        atomic_write_text(self.csv_path, csv_text)
        metrics_text = render_prometheus_cache(self.csv_path, self.args.metric_name, self.args.short_metric_name)
        atomic_write_text(self.prom_path, metrics_text)
        now = int(time.time())
        rows = csv_rows_from_lines(lines)
        previous_snapshot = load_json_file(self.state_path)
        current_snapshot = snapshot_from_rows(rows, self.args, now)
        # EN: Diff is computed before state.json is replaced so a failed scan keeps the old baseline.
        # RU: Diff считается до замены state.json, чтобы при ошибке сохранялся старый baseline.
        current_snapshot = update_change_state(previous_snapshot, current_snapshot, now)
        atomic_write_json(self.state_path, current_snapshot)
        duration = time.time() - started_at
        with self.lock:
            self.metrics_text = metrics_text
            self.last_error = ""
            self.last_success = time.time()
            self.last_scan_duration = duration
            self.last_scan_success = 1
            self.rows_seen = row_count
            self.apps_seen = app_count
            self.current_snapshot = current_snapshot
        logging.info("Finished OSS inventory scan in %.1fs", duration)

    def scan_keep_old_cache(self) -> bool:
        """Run a scan without deleting the previous cache on failure. / Запустить scan без потери старого cache.

        Returns:
            True on success, False when the scan failed. /
            True при успехе, False при ошибке scan.

        Error handling:
            EN: Exceptions are logged and self-metrics are updated; old metrics remain served.
            RU: Exceptions логируются и self-metrics обновляются; старые metrics продолжают отдаваться.
        """

        try:
            self.scan()
            return True
        except Exception as exc:
            logging.exception("OSS inventory scan failed: %s", exc)
            with self.lock:
                self.last_error = str(exc)
                self.last_scan_success = 0
                self.scan_errors += 1
            return False

    def current_metrics(self) -> str:
        """Return current metrics text. / Вернуть текущий текст metrics.

        Returns:
            Inventory metrics plus tracking and self-metrics, or empty string. /
            Inventory metrics плюс tracking/self-metrics или пустую строку.
        """

        with self.lock:
            if not self.metrics_text:
                return ""
            return self.metrics_text + self.tracking_metrics_text() + self.internal_metrics_text()

    def internal_metrics_text(self) -> str:
        """Render exporter self-metrics. / Сформировать внутренние metrics exporter-а.

        Returns:
            Prometheus text for scan health, freshness, and counts. /
            Prometheus text для health scan, freshness и счетчиков.
        """

        labels = base_labels_from_snapshot(self.current_snapshot, self.args)
        software_changes = previous_change_map(self.current_snapshot, "software_last_changes")
        host_changes = previous_change_map(self.current_snapshot, "host_last_changes")
        return "\n".join(
            [
                f"# HELP {INTERNAL_METRIC_PREFIX}_scan_success Whether the last OSS inventory scan succeeded.",
                f"# TYPE {INTERNAL_METRIC_PREFIX}_scan_success gauge",
                metric_line(f"{INTERNAL_METRIC_PREFIX}_scan_success", labels, self.last_scan_success),
                f"# HELP {INTERNAL_METRIC_PREFIX}_last_success_timestamp Unix timestamp of the last successful OSS inventory scan.",
                f"# TYPE {INTERNAL_METRIC_PREFIX}_last_success_timestamp gauge",
                metric_line(f"{INTERNAL_METRIC_PREFIX}_last_success_timestamp", labels, f"{self.last_success:.0f}"),
                f"# HELP {INTERNAL_METRIC_PREFIX}_last_scan_duration_seconds Duration of the last OSS inventory scan in seconds.",
                f"# TYPE {INTERNAL_METRIC_PREFIX}_last_scan_duration_seconds gauge",
                metric_line(f"{INTERNAL_METRIC_PREFIX}_last_scan_duration_seconds", labels, f"{self.last_scan_duration:.6f}"),
                f"# HELP {INTERNAL_METRIC_PREFIX}_rows_seen_total Inventory rows seen in the last successful scan.",
                f"# TYPE {INTERNAL_METRIC_PREFIX}_rows_seen_total gauge",
                metric_line(f"{INTERNAL_METRIC_PREFIX}_rows_seen_total", labels, self.rows_seen),
                f"# HELP {INTERNAL_METRIC_PREFIX}_apps_seen_total Unique application names seen in the last successful scan.",
                f"# TYPE {INTERNAL_METRIC_PREFIX}_apps_seen_total gauge",
                metric_line(f"{INTERNAL_METRIC_PREFIX}_apps_seen_total", labels, self.apps_seen),
                f"# HELP {INTERNAL_METRIC_PREFIX}_scan_errors_total Failed OSS inventory scans since exporter start.",
                f"# TYPE {INTERNAL_METRIC_PREFIX}_scan_errors_total counter",
                metric_line(f"{INTERNAL_METRIC_PREFIX}_scan_errors_total", labels, self.scan_errors),
                f"# HELP {INTERNAL_METRIC_PREFIX}_last_changes_tracked_total Last-change records tracked in state.json.",
                f"# TYPE {INTERNAL_METRIC_PREFIX}_last_changes_tracked_total gauge",
                metric_line(f"{INTERNAL_METRIC_PREFIX}_last_changes_tracked_total", labels, len(software_changes) + len(host_changes)),
            ]
        ) + "\n"

    def tracking_metrics_text(self) -> str:
        """Render change-tracking metrics. / Сформировать metrics отслеживания изменений.

        Returns:
            Prometheus text for fingerprints, host details, and current last changes. /
            Prometheus text для fingerprints, host details и текущих last changes.
        """

        if not self.current_snapshot:
            return ""
        base_labels = base_labels_from_snapshot(self.current_snapshot, self.args)
        host = self.current_snapshot.get("host") if isinstance(self.current_snapshot.get("host"), dict) else {}
        host_info_labels = list(base_labels)
        host_info_labels.extend(
            [
                ("os", str(host.get("os", ""))),
                ("os_version", str(host.get("os_version", ""))),
                ("host_type", str(host.get("host_type", ""))),
                ("virt", str(host.get("virt", ""))),
            ]
        )

        lines = [
            f"# HELP {INTERNAL_METRIC_PREFIX}_software_fingerprint Stable fingerprint of current OSS software set.",
            f"# TYPE {INTERNAL_METRIC_PREFIX}_software_fingerprint gauge",
            metric_line(
                f"{INTERNAL_METRIC_PREFIX}_software_fingerprint",
                base_labels,
                self.current_snapshot.get("software_fingerprint", 0),
            ),
            f"# HELP {INTERNAL_METRIC_PREFIX}_host_fingerprint Stable fingerprint of current host-level inventory data.",
            f"# TYPE {INTERNAL_METRIC_PREFIX}_host_fingerprint gauge",
            metric_line(
                f"{INTERNAL_METRIC_PREFIX}_host_fingerprint",
                base_labels,
                self.current_snapshot.get("host_fingerprint", 0),
            ),
            f"# HELP {INTERNAL_METRIC_PREFIX}_host_info Host-level inventory labels from the synthetic opsys row.",
            f"# TYPE {INTERNAL_METRIC_PREFIX}_host_info gauge",
            metric_line(f"{INTERNAL_METRIC_PREFIX}_host_info", host_info_labels, 1),
            f"# HELP {INTERNAL_METRIC_PREFIX}_host_cpu_cores Host CPU cores from the synthetic opsys row.",
            f"# TYPE {INTERNAL_METRIC_PREFIX}_host_cpu_cores gauge",
            metric_line(f"{INTERNAL_METRIC_PREFIX}_host_cpu_cores", base_labels, host.get("cpu_cores", 0)),
            f"# HELP {INTERNAL_METRIC_PREFIX}_host_ram_mb Host RAM in MB from the synthetic opsys row.",
            f"# TYPE {INTERNAL_METRIC_PREFIX}_host_ram_mb gauge",
            metric_line(f"{INTERNAL_METRIC_PREFIX}_host_ram_mb", base_labels, host.get("ram_mb", 0)),
            f"# HELP {INTERNAL_METRIC_PREFIX}_host_disk_gb Host disk size in GB from the synthetic opsys row.",
            f"# TYPE {INTERNAL_METRIC_PREFIX}_host_disk_gb gauge",
            metric_line(f"{INTERNAL_METRIC_PREFIX}_host_disk_gb", base_labels, host.get("disk_gb", 0)),
            f"# HELP {INTERNAL_METRIC_PREFIX}_last_change_timestamp Unix timestamp when the current last-change state was observed.",
            f"# TYPE {INTERNAL_METRIC_PREFIX}_last_change_timestamp gauge",
        ]
        change_records = []
        change_records.extend(previous_change_map(self.current_snapshot, "software_last_changes").values())
        change_records.extend(previous_change_map(self.current_snapshot, "host_last_changes").values())
        for record in change_records:
            labels = record.get("labels") if isinstance(record.get("labels"), dict) else {}
            try:
                change_timestamp = int(record.get("change_timestamp", 0))
            except (TypeError, ValueError):
                continue
            lines.append(
                metric_line(
                    f"{INTERNAL_METRIC_PREFIX}_last_change_timestamp",
                    base_labels + [(str(name), str(value)) for name, value in sorted(labels.items())],
                    change_timestamp,
                )
            )
        return "\n".join(lines) + "\n"


def scheduler(cache: InventoryCache, interval: int, stop_event: threading.Event) -> None:
    """Run periodic scans until stopped. / Выполнять периодические scans до остановки.

    Args:
        cache: Inventory cache to refresh. / Cache инвентаризации для обновления.
        interval: Scan interval in seconds. / Интервал scan в секундах.
        stop_event: Shutdown signal. / Сигнал остановки.

    Returns:
        None. / None.
    """

    while not stop_event.wait(interval):
        cache.scan_keep_old_cache()


class MetricsHandler(BaseHTTPRequestHandler):
    """HTTP request handler for exporter endpoints. / HTTP handler endpoint-ов exporter-а.

    Endpoints:
        EN: `/metrics` returns Prometheus text; `/health` and `/-/healthy` return ok.
        RU: `/metrics` отдает Prometheus text; `/health` и `/-/healthy` отдают ok.
    """

    server_version = "oss-inventory-exporter/1.0"

    def do_GET(self) -> None:
        """Serve supported GET endpoints. / Обработать поддерживаемые GET endpoints.

        Returns:
            None. Writes the HTTP response. / None. Записывает HTTP response.
        """

        if self.path.split("?", 1)[0] == "/metrics":
            self.handle_metrics()
            return
        if self.path.split("?", 1)[0] in ("/-/healthy", "/health"):
            self.write_text(HTTPStatus.OK, "ok\n", "text/plain; charset=utf-8")
            return
        self.write_text(HTTPStatus.NOT_FOUND, "not found\n", "text/plain; charset=utf-8")

    def handle_metrics(self) -> None:
        """Serve the in-memory Prometheus cache. / Отдать Prometheus cache из памяти.

        Returns:
            None. Writes 200 with metrics or 503 before the first successful scan. /
            None. Пишет 200 с metrics или 503 до первого успешного scan.
        """

        metrics = self.server.inventory_cache.current_metrics()
        if not metrics:
            self.write_text(
                HTTPStatus.SERVICE_UNAVAILABLE,
                "# oss-inventory-exporter has no metrics cache\n",
                "text/plain; version=0.0.4; charset=utf-8",
            )
            return
        self.write_text(HTTPStatus.OK, metrics, "text/plain; version=0.0.4; charset=utf-8")

    def write_text(self, status: HTTPStatus, text: str, content_type: str) -> None:
        """Write a text response. / Записать текстовый HTTP response.

        Args:
            status: HTTP status. / HTTP status.
            text: Response body. / Тело response.
            content_type: Content-Type header. / Заголовок Content-Type.

        Returns:
            None. / None.
        """

        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: object) -> None:
        """Route access logs through logging. / Направить access logs через logging.

        Args:
            fmt: http.server log format string. / Строка формата http.server.
            args: Format arguments. / Аргументы форматирования.

        Returns:
            None. / None.
        """

        logging.info("%s - %s", self.address_string(), fmt % args)


class InventoryHTTPServer(ThreadingHTTPServer):
    """HTTP server carrying the inventory cache. / HTTP server с объектом inventory cache.

    Args:
        server_address: Bind address tuple. / Кортеж адреса bind.
        handler_class: Request handler class. / Класс request handler.
        inventory_cache: Shared cache used by handlers. / Общий cache для handlers.
    """

    daemon_threads = True

    def __init__(self, server_address, handler_class, inventory_cache: InventoryCache):
        super().__init__(server_address, handler_class)
        self.inventory_cache = inventory_cache


def configure_logging(level_name: str) -> None:
    """Configure process logging. / Настроить process logging.

    Args:
        level_name: Python logging level name. / Имя уровня Python logging.

    Returns:
        None. / None.
    """

    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(message)s")


def serve(args: argparse.Namespace, cache: InventoryCache, stop_event: threading.Event) -> None:
    """Start the HTTP or HTTPS server. / Запустить HTTP или HTTPS server.

    Args:
        args: Runtime settings. / Runtime-настройки.
        cache: Inventory cache served by `/metrics`. / Inventory cache для `/metrics`.
        stop_event: Shutdown signal shared with scheduler. / Сигнал остановки для scheduler.

    Returns:
        None. Blocks until a shutdown signal arrives. /
        None. Блокируется до сигнала остановки.

    Raises:
        OSError: Bind/listen failed. / Ошибка bind/listen.
        ssl.SSLError: TLS context setup failed. / Ошибка настройки TLS context.
    """

    server = InventoryHTTPServer((args.bind_ip, args.port), MetricsHandler, cache)
    if args.scheme == "https":
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.tls_cert_file, args.tls_key_file)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    logging.info("Listening on %s://%s:%s/metrics", args.scheme, args.bind_ip, args.port)

    def shutdown_server(signum, _frame) -> None:
        logging.info("Received signal %s, stopping", signum)
        stop_event.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, shutdown_server)
    signal.signal(signal.SIGINT, shutdown_server)
    try:
        server.serve_forever()
    finally:
        server.server_close()


def main(argv: Sequence[str]) -> int:
    """Program entrypoint. / Точка входа программы.

    Args:
        argv: Command-line arguments without program name. / Аргументы без имени программы.

    Returns:
        Process exit code. / Код завершения процесса.
    """

    args = parse_args(argv)
    configure_logging(args.log_level)
    try:
        validate_metric_name(args.metric_name)
        validate_metric_name(args.short_metric_name)
    except ValueError as exc:
        logging.error("%s", exc)
        return 2

    cache = InventoryCache(args)
    cache.load_from_disk()
    scan_ok = cache.scan_keep_old_cache()
    if args.once:
        return 0 if scan_ok else 1

    stop_event = threading.Event()
    scan_thread = threading.Thread(
        target=scheduler,
        args=(cache, args.scan_interval, stop_event),
        name="oss-inventory-scheduler",
        daemon=True,
    )
    scan_thread.start()
    serve(args, cache, stop_event)
    stop_event.set()
    scan_thread.join(timeout=5)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
