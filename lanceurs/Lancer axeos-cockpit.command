#!/bin/sh
# Double-clic (macOS) : lance axeos-cockpit, la page s ouvre dans le navigateur.
cd "$(dirname "$0")/.." || exit 1
exec python3 axeos_cockpit.py "$@"
