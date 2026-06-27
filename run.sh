#!/bin/bash
# Run the full agent — uses explicit Python path (cron has no PATH)
cd "$(dirname "$0")"
exec /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 main.py
