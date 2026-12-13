#!/usr/bin/env bash
# Render the real district layout over its source-coordinate topology.
set -eu
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 -B "$ROOT/tools/04_render_capital_layout.py" "$@"
