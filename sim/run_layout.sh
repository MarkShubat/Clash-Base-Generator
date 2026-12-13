#!/usr/bin/env bash
# Проверочная атака по базе:  bash sim/run_layout.sh [ФАЙЛ.json] [--troops N] [--card "capital:Super Barbarian"]
set -euo pipefail
source "$(dirname "$0")/env.sh"
[ -n "$ENGINE" ] || { echo "Не найден ../clash-battle-engine; см. bash sim/check_env.sh"; exit 1; }
export ENGINE
export CLASH_TRIAL_RUNTIME="${CLASH_TRIAL_RUNTIME:-$ENGINE/.tools/game-runtime/android-api34-x86_64.tar}"
[ -f "$CLASH_TRIAL_RUNTIME" ] || { echo "Нет userland: bash sim/export_userland.sh"; exit 1; }
if [ $# -eq 0 ] || [[ "$1" == --* ]]; then set -- "$ROOT/examples/golem_quarry/valid.board.json" "$@"; fi
exec python3 -B "$ROOT/sim/run_layout.py" "$@"
