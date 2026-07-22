#!/usr/bin/env python3
"""Convert collect_oss_version CSV files to Prometheus textfile metrics.

RU: Читает CSV-файлы из указанного каталога и создает .prom-файл
с полным и сокращенным наборами метрик.
"""

import argparse
import csv
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple


SCAN_TIME_FORMAT = "%d-%m-%Y %H:%M"
METRIC_NAME_RE = re.compile(r"^[A-Za-z_:][A-Za-z0-9_:]*$")
SCAN_TIME_COLUMNS = ("scandate", "SCANDATE", "ScanDate", "scan_time")
SHORT_EXCLUDED_COLUMNS = {
    "BindIP",
    "BINDIP",
    "bindip",
    "BinPath",
    "BINPATH",
    "binpath",
    "Details",
    "DETAILS",
    "details",
    "Port",
    "PORT",
    "port",
    "scandate",
    "SCANDATE",
    "TLS",
    "Tls",
    "tls",
    "binary_path",
    "connection_type",
    "scan_time",
    "ScanDate",
}
LABEL_NAME_MAP = {
    "appname": "appname",
    "bindip": "bindip",
    "binpath": "binpath",
    "details": "details",
    "env": "env",
    "Env": "env",
    "group": "group",
    "InformSys": "is",
    "informsys": "is",
    "nodename": "nodename",
    "os": "os",
    "port": "port",
    "run": "run",
    "tls": "tls",
    "version": "version",
    "APPNAME": "appname",
    "BINDIP": "bindip",
    "BINPATH": "binpath",
    "DETAILS": "details",
    "ENV": "env",
    "GROUP": "group",
    "INFORMSYS": "is",
    "NODENAME": "nodename",
    "OS": "os",
    "PORT": "port",
    "RUN": "run",
    "TLS": "tls",
    "VERSION": "version",
    "app": "appname",
    "application": "appname",
    "BinPath": "binpath",
    "BindIP": "bindip",
    "Details": "details",
    "is": "is",
    "Port": "port",
    "Run": "run",
    "software": "appname",
    "Tls": "tls",
    "Version": "version",
}
Labels = Tuple[Tuple[str, str], ...]
Sample = Tuple[Labels, int]


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse command-line arguments. / Разобрать аргументы командной строки."""

    parser = argparse.ArgumentParser(
        description="Convert collect_oss_version CSV files from a directory to a Prometheus .prom file."
    )
    parser.add_argument("csv_dir", help="directory with collect_oss_version *.csv files")
    parser.add_argument(
        "--metric-name",
        default="oss_version_and_port",
        help="Prometheus metric name for full rows, default: oss_version_and_port",
    )
    parser.add_argument(
        "--short-metric-name",
        default="oss_version",
        help="Prometheus metric name without binpath, bindip, details, port, and tls labels, default: oss_version",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="result .prom file path, default: ./<csv_dir_name>.prom",
    )
    return parser.parse_args(argv)


def validate_metric_name(name: str) -> None:
    """Fail if a metric name is not valid for Prometheus text format."""

    if not METRIC_NAME_RE.match(name):
        raise ValueError(f"invalid Prometheus metric name: {name}")


def scan_time_to_epoch(scan_time: str) -> int:
    """Convert dd-mm-yyyy HH:MM local time to Unix epoch seconds."""

    return int(datetime.strptime(scan_time, SCAN_TIME_FORMAT).timestamp())


def prom_escape(value: object) -> str:
    """Escape a label value for Prometheus text exposition."""

    return str(value if value is not None else "").replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def metric_label_name(csv_header: str) -> str:
    """Map CSV header names to Prometheus label names."""

    return LABEL_NAME_MAP.get(csv_header, csv_header)


def scan_time_column(headers: Iterable[str]) -> str:
    """Find the scan timestamp column in new or legacy CSV headers."""

    for column in SCAN_TIME_COLUMNS:
        if column in headers:
            return column
    return ""


def label_key(
    row: Dict[str, str],
    headers: Iterable[str],
    excluded: Iterable[str],
    fallback_instance: str,
) -> Labels:
    """Build a stable metric label key from a CSV row."""

    excluded_set = set(excluded)
    labels = [(metric_label_name(header), row.get(header, "")) for header in headers if header not in excluded_set]
    return tuple(labels)


def labels_to_text(labels: Labels) -> str:
    """Format labels for Prometheus text exposition."""

    return ",".join(f'{name}="{prom_escape(value)}"' for name, value in labels)


def read_csv_samples(csv_path: Path) -> Tuple[List[Sample], List[Sample]]:
    """Read one collect_oss_version CSV and return full and short samples."""

    full_samples: List[Sample] = []
    short_samples: List[Sample] = []

    with csv_path.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file, delimiter=";")
        headers = reader.fieldnames or []
        scan_time_header = scan_time_column(headers)
        if not scan_time_header:
            raise ValueError(f"{csv_path}: missing required scandate column")

        for line_number, row in enumerate(reader, start=2):
            if not row or all(not (value or "").strip() for value in row.values()):
                continue
            if None in row:
                raise ValueError(f"{csv_path}:{line_number}: row has more fields than the header")

            try:
                epoch = scan_time_to_epoch(row.get(scan_time_header, ""))
            except ValueError as exc:
                raise ValueError(f"{csv_path}:{line_number}: invalid scandate: {row.get(scan_time_header, '')}") from exc

            full_samples.append((label_key(row, headers, set(SCAN_TIME_COLUMNS), csv_path.stem), epoch))
            short_samples.append(
                (
                    label_key(
                        row,
                        headers,
                        SHORT_EXCLUDED_COLUMNS,
                        csv_path.stem,
                    ),
                    epoch,
                )
            )

    return full_samples, short_samples


def newest_samples(samples: Iterable[Sample]) -> Dict[Labels, int]:
    """Deduplicate samples by labels, keeping the newest timestamp value."""

    result: Dict[Labels, int] = {}
    for labels, epoch in samples:
        if labels not in result or epoch > result[labels]:
            result[labels] = epoch
    return result


def render_metric(metric_name: str, help_text: str, samples: Dict[Labels, int]) -> List[str]:
    """Render one Prometheus gauge metric family."""

    lines = [f"# HELP {metric_name} {help_text}", f"# TYPE {metric_name} gauge"]
    for labels, epoch in sorted(samples.items()):
        lines.append(f"{metric_name}{{{labels_to_text(labels)}}} {epoch}")
    return lines


def default_output_path(csv_dir: Path) -> Path:
    """Return the default output path for a CSV directory."""

    return Path(f"{csv_dir.name}.prom")


def validate_output_path(output_path: Path) -> None:
    """Fail if the output path cannot be written."""

    parent = output_path.parent
    if parent and not parent.exists():
        raise ValueError(f"output directory does not exist: {parent}")
    if output_path.exists() and output_path.is_dir():
        raise ValueError(f"output path is a directory: {output_path}")


def convert_directory(csv_dir: Path, metric_name: str, short_metric_name: str, output_path: Path) -> Path:
    """Convert all *.csv files in a directory to <directory_name>.prom."""

    if not csv_dir.exists():
        raise ValueError(f"directory does not exist: {csv_dir}")
    if not csv_dir.is_dir():
        raise ValueError(f"path is not a directory: {csv_dir}")

    csv_paths = sorted(path for path in csv_dir.iterdir() if path.is_file() and path.suffix == ".csv")
    if not csv_paths:
        raise ValueError(f"no *.csv files found in {csv_dir}")

    full_samples: List[Sample] = []
    short_samples: List[Sample] = []
    for csv_path in csv_paths:
        csv_full_samples, csv_short_samples = read_csv_samples(csv_path)
        full_samples.extend(csv_full_samples)
        short_samples.extend(csv_short_samples)

    validate_output_path(output_path)
    output_lines: List[str] = []
    output_lines.extend(
        render_metric(
            metric_name,
            "OSS inventory rows exported from collect_oss_version CSV files.",
            newest_samples(full_samples),
        )
    )
    output_lines.append("")
    output_lines.extend(
        render_metric(
            short_metric_name,
            "OSS inventory rows without binpath, bindip, details, port, and tls labels.",
            newest_samples(short_samples),
        )
    )
    output_path.write_text("\n".join(output_lines) + "\n", encoding="utf-8")
    return output_path


def main(argv: Sequence[str]) -> int:
    """Program entrypoint. / Точка входа."""

    args = parse_args(argv)
    try:
        validate_metric_name(args.metric_name)
        validate_metric_name(args.short_metric_name)
        csv_dir = Path(args.csv_dir)
        output_path = Path(args.output) if args.output else default_output_path(csv_dir)
        output_path = convert_directory(csv_dir, args.metric_name, args.short_metric_name, output_path)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(output_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
