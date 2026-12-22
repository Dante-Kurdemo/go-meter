#!/bin/sh
# Install for the current user without sudo.
set -eu
exec "${PYTHON:-/usr/bin/python3}" -B "$(dirname "$0")/installer.py" install "$@"
