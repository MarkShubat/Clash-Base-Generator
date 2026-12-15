#!/usr/bin/env bash
# Две атаки на район с переносом состояния:
# bash sim/two_attacks.sh ПЕРВАЯ.json [ВТОРАЯ.json] --base БАЗА.json [--tries 200]
set -euo pipefail
source "$(dirname "$0")/env.sh"
[ -n "$ENGINE" ] || { echo "Не найден ../clash-battle-engine; см. bash sim/check_env.sh"; exit 1; }
export ENGINE
export CLASH_TRIAL_RUNTIME="${CLASH_TRIAL_RUNTIME:-$ENGINE/.tools/game-runtime/android-api34-x86_64.tar}"
[ -f "$CLASH_TRIAL_RUNTIME" ] || { echo "Нет userland: bash sim/export_userland.sh"; exit 1; }
exec python3 -B "$ROOT/sim/two_attacks.py" "$@"
