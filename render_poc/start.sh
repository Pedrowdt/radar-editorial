#!/bin/sh
set -eu

if [ "${1:-}" = "probe" ]; then
    python -m render_poc.probe
fi
unset RADAR_POC_CASES
exec gunicorn --bind "0.0.0.0:${PORT:-10000}" --workers 1 \
    --timeout 10 --error-logfile /dev/null render_poc.health:application
