#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 run.py --home ./data/runtime --port 8765
