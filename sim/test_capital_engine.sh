#!/usr/bin/env bash
# Run the upstream Capital/Builder Base acceptance suite against our prepared 19.32.4 runtime.
set -euo pipefail
source "$(dirname "$0")/env.sh"

[ -n "$ENGINE" ] || { echo "Не найден ../clash-battle-engine; обнови fork и проверь sim/check_env.sh"; exit 1; }
[ -f "$ENGINE/tools/village-viewer/test_native_trial.py" ] || { echo "В checkout движка нет test_native_trial.py. Нужен upstream HEAD 6f16943 или новее."; exit 1; }
[ -d "$ENGINE/extracts/derived/game-data-19.32.4/game_database" ] || { echo "Нет подготовленной базы 19.32.4. Сначала выполни bash sim/verify.sh."; exit 1; }

if [ -n "${CLASH_TRIAL_SERIAL:-}" ]; then
  export CLASH_TRIAL_SERIAL
else
  runtime="${CLASH_TRIAL_RUNTIME:-$ENGINE/.tools/game-runtime/android-api34-x86_64.tar}"
  [ -f "$runtime" ] || { echo "Не найден Android userland archive: $runtime"; echo "Задай CLASH_TRIAL_RUNTIME или CLASH_TRIAL_SERIAL."; exit 1; }
  export CLASH_TRIAL_RUNTIME="$runtime"
fi

cd "$ENGINE"
python3 -B -m unittest discover -s tools/village-viewer -p test_native_trial.py -v
