#!/bin/bash
# Refresh the current Sabor from sabor.hr by hand (manage.py sync_sabor).
# The running site does this itself once a week (webapp/sabor_now.py,
# start_sync_scheduler). Log: logs/sync_sabor.log. A failed run is a
# SaborSync row with ok=false, and Sabor danas says the last check failed.
cd "$(dirname "$0")/.." || exit 1
{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S')"
  ./venv/bin/python manage.py sync_sabor
  echo "exit $?"
} >> logs/sync_sabor.log 2>&1
