#!/usr/bin/env python3
"""CLI wrapper for OSS inventory collection.

EN: Runs the shared inventory engine and prints semicolon-separated rows.
RU: Запускает общую библиотеку инвентаризации и печатает строки через `;`.
"""

import sys

from oss_inventory_scanner.oss_inventory import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
