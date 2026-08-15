#!/bin/sh
# Daily EOD: refresh caches, rebuild the publish bundle, push to GitHub.
# Run after ~19:00 IST: ./scripts/eod.sh
set -e
cd "$(dirname "$0")/.."
venv/bin/python cli.py scan --refresh
venv/bin/python scripts/publish.py
git add publish
git commit -m "data: EOD $(date +%F)" || echo "publish bundle unchanged"
git push
