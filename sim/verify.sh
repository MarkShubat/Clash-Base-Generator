#!/usr/bin/env bash
# Готовит движок из APK и прогоняет эталонный бой обычной деревни.
set -eu
source "$(dirname "$0")/env.sh"
[ -n "$ENGINE" ] && [ -n "$NDK" ] && [ -f "$APK" ] || { echo "Чего-то нет: bash sim/check_env.sh"; exit 1; }
log="$LOGS/verify.log"
run() { "$@" >"$log" 2>&1 || { echo "ОШИБКА. Последние строки $log:"; tail -8 "$log"; exit 1; }; }

cd "$ENGINE"
run python3 -B tools/clash-replay/prepare_game.py --apk "$APK" --ndk "$NDK"
# Fedora: разрешить контейнеру читать подготовленные файлы
if [ "$(getenforce 2>/dev/null)" = Enforcing ]; then
  run chcon -Rt container_file_t .tools/game-runtime/19.32.4
fi
run python3 -B tools/clash-replay/verify_reference.py --apk "$APK"
tail -1 "$log"
