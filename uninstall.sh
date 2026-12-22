#!/bin/sh
# Keep settings and credentials unless --purge is explicitly requested.
set -eu
exec "${PYTHON:-/usr/bin/python3}" -B "$(dirname "$0")/installer.py" uninstall "$@"
