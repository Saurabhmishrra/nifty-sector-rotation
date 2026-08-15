#!/bin/sh
# Local dashboard, with refresh enabled.
#
# Read-only is the default everywhere, so that an unconfigured or misconfigured
# host can never expose the Refresh button to the public. Local use opts in.
set -e
cd "$(dirname "$0")/.."
SR_ALLOW_LOCAL_REFRESH=1 venv/bin/streamlit run app.py "$@"
