#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"

if command -v python3 >/dev/null 2>&1; then
  exec python3 "$SCRIPT_DIR/collect_oss_info.py" "$@"
fi

echo "ERROR: python3 is required to run collect_oss_info.py" >&2
exit 127
