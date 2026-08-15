#!/bin/sh
# Daily EOD: refresh caches, rebuild the publish bundle, push to GitHub.
# Run after ~19:00 IST: ./scripts/eod.sh
set -e
cd "$(dirname "$0")/.."
venv/bin/python cli.py scan --refresh
venv/bin/python scripts/publish.py
git add publish
if git diff --cached --quiet -- publish; then
    echo "publish bundle unchanged"
else
    # Never sweep unrelated files a developer happened to have staged into the
    # unattended data commit.
    git commit --only -m "data: EOD $(date +%F)" -- publish
fi
git push
