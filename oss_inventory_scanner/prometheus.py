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
    """Parse command-line arguments. / Разобрать аргументы командной строки.

    Args:
        argv: Command-line arguments without program name. /
            Аргументы командной строки без имени программы.

    Returns:
        Parsed argparse namespace. / Объект argparse Namespace.
    """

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
    """Validate a Prometheus metric name. / Проверить имя Prometheus metric.

    Args:
        name: Candidate metric name. / Проверяемое имя metric.

    Returns:
        None. / None.

    Raises:
        ValueError: Metric name is invalid. / Имя metric некорректно.
    """

    if not METRIC_NAME_RE.match(name):
        raise ValueError(f"invalid Prometheus metric name: {name}")


def scan_time_to_epoch(scan_time: str) -> int:
    """Convert scanner time to epoch seconds. / Преобразовать время scanner-а в epoch seconds.

    Args:
        scan_time: Timestamp in dd-mm-yyyy HH:MM local time. /
            Timestamp в локальном формате dd-mm-yyyy HH:MM.

    Returns:
        Unix epoch seconds. / Unix epoch seconds.

    Raises:
        ValueError: Timestamp does not match the expected format. /
            Timestamp не соответствует ожидаемому формату.
    """

    return int(datetime.strptime(scan_time, SCAN_TIME_FORMAT).timestamp())


def prom_escape(value: object) -> str:
    """Escape a Prometheus label value. / Экранировать значение Prometheus label.

    Args:
        value: Raw label value. / Исходное значение label.

    Returns:
        Text safe for Prometheus exposition label values. /
        Текст, безопасный для label value в Prometheus exposition.
    """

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
    """Build a stable metric label key from a CSV row. / Собрать стабильный ключ labels из CSV.

    Args:
        row: CSV row. / CSV-строка.
        headers: CSV headers preserving source order. / CSV-заголовки в исходном порядке.
        excluded: Headers excluded from the label set. / Заголовки, исключенные из labels.
        fallback_instance: Reserved compatibility argument. / Зарезервированный аргумент совместимости.

    Returns:
        Ordered label tuple. / Упорядоченный кортеж labels.
    """

    excluded_set = set(excluded)
    labels = [(metric_label_name(header), row.get(header, "")) for header in headers if header not in excluded_set]
    return tuple(labels)


def labels_to_text(labels: Labels) -> str:
    """Format labels for Prometheus text exposition."""

    return ",".join(f'{name}="{prom_escape(value)}"' for name, value in labels)


def read_csv_samples(csv_path: Path) -> Tuple[List[Sample], List[Sample]]:
    """Read one scanner CSV and return Prometheus samples. / Прочитать CSV scanner-а и вернуть samples.

    Args:
        csv_path: Path to a semicolon-separated scanner CSV file. /
            Путь к CSV scanner-а с разделителем `;`.

    Returns:
        Tuple of full-label samples and short-label samples. /
        Кортеж samples с полным и сокращенным набором labels.

    Raises:
        ValueError: Required scan time column is missing or invalid. /
            Обязательная колонка времени scan отсутствует или некорректна.
    """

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

            # EN: The metric value is the scan timestamp; labels carry inventory data.
            # RU: Значение metric - timestamp scan; данные инвентаризации находятся в labels.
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
    """Deduplicate samples by label set. / Дедуплицировать samples по labels.

    Args:
        samples: Samples from one or more CSV files. / Samples из одного или нескольких CSV.

    Returns:
        Mapping label set -> newest timestamp. / Словарь label set -> самый новый timestamp.
    """

    result: Dict[Labels, int] = {}
    for labels, epoch in samples:
        if labels not in result or epoch > result[labels]:
            result[labels] = epoch
    return result


def render_metric(metric_name: str, help_text: str, samples: Dict[Labels, int]) -> List[str]:
    """Render one Prometheus gauge metric family. / Сформировать одну gauge metric family.

    Args:
        metric_name: Prometheus metric name. / Имя Prometheus metric.
        help_text: HELP line text. / Текст HELP line.
        samples: Mapping of labels to sample values. / Словарь labels -> sample value.

    Returns:
        Text exposition lines. / Строки text exposition.
    """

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
    """Convert all CSV files in a directory. / Конвертировать все CSV в каталоге.

    Args:
        csv_dir: Directory with scanner CSV files. / Каталог с CSV scanner-а.
        metric_name: Full metric name. / Имя полной metric.
        short_metric_name: Short metric name. / Имя сокращенной metric.
        output_path: Destination `.prom` path. / Целевой путь `.prom`.

    Returns:
        Written output path. / Путь записанного файла.

    Raises:
        ValueError: Input directory or output path is invalid. /
            Входной каталог или выходной путь некорректен.
    """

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
