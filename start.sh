#!/bin/sh
# Użyj systemowego Pythona z PyQt5 zainstalowanym przez apt.
set -eu
cd "$(dirname "$0")"
if ! /usr/bin/python3 -c 'from PyQt5 import QtWidgets, QtGui' 2>/dev/null; then
    echo "Najpierw wykonaj: sudo apt install python3-pyqt5 conky-all libsecret-tools"
    exit 1
fi
exec /usr/bin/python3 -B ./meter.py "$@"
