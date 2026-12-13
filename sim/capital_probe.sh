#!/usr/bin/env bash
# Этап 2.0: пробный бой в районе Столицы на подготовленном runtime (после sim/verify.sh).
set -eu
source "$(dirname "$0")/env.sh"
[ -n "$ENGINE" ] && [ -n "$NDK" ] || { echo "Чего-то нет: bash sim/check_env.sh"; exit 1; }
exec python3 -B "$ROOT/tools/03_capital_probe.py" --engine "$ENGINE" --ndk "$NDK" "$@"
