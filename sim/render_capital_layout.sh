#!/usr/bin/env bash
# Render the real district layout over its source-coordinate topology.
set -eu
source "$(dirname "$0")/env.sh"
[ -n "$ENGINE" ] || { echo "Не найден соседний clash-battle-engine: задайте ENGINE=/path/to/clash-battle-engine"; exit 1; }
exec python3 -B "$ROOT/tools/04_render_capital_layout.py" --engine "$ENGINE" "$@"
