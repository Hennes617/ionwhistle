#!/bin/sh
set -eu
command -v python3 >/dev/null || { echo "Install Python 3.9 or newer first." >&2; exit 1; }
exec python3 "$(dirname "$0")/station.py" uninstall "$@"
