#!/bin/sh
set -eu
python=${PYTHON:-/usr/bin/python3}
if ! "$python" -c 'from PyQt5 import QtWidgets, QtGui' 2>/dev/null; then
    echo "PyQt5 is required. On Debian/Ubuntu, run sudo apt install python3-pyqt5" >&2
    exit 1
fi
exec "$python" -B "$(dirname "$0")/meter.py" "$@"
