#!/usr/bin/env bash
# Коэволюция базы и атаки:
# bash sim/coevolve.sh РЕЦЕПТ.json --base БАЗА.json --run gq
set -euo pipefail
source "$(dirname "$0")/env.sh"
[ -n "$ENGINE" ] || { echo "Не найден ../clash-battle-engine; см. bash sim/check_env.sh"; exit 1; }
export ENGINE
export CLASH_TRIAL_RUNTIME="${CLASH_TRIAL_RUNTIME:-$ENGINE/.tools/game-runtime/android-api34-x86_64.tar}"
[ -f "$CLASH_TRIAL_RUNTIME" ] || { echo "Нет userland: bash sim/export_userland.sh"; exit 1; }
exec python3 -B "$ROOT/sim/coevolve.py" "$@"
