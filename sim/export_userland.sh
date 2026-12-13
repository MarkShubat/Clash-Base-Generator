#!/usr/bin/env bash
# Один раз: запускает эмулятор офлайн, выгружает системные библиотеки Android, выключает его.
set -eu
source "$(dirname "$0")/env.sh"
[ -n "$ENGINE" ] || { echo "Не найдена папка движка рядом с проектом"; exit 1; }
target="$ENGINE/.tools/game-runtime/android-api34-x86_64.tar"
[ -f "$target" ] && { echo "OK: уже есть $target"; exit 0; }
adb="$SDK/platform-tools/adb"; dev=emulator-5554; log="$LOGS/emulator.log"

"$SDK/emulator/emulator" -avd clash -port 5554 -no-window -no-audio -no-boot-anim -no-snapshot >"$log" 2>&1 &
pid=$!
trap '"$adb" -s $dev emu kill >/dev/null 2>&1 || kill $pid 2>/dev/null || true' EXIT

echo "загрузка эмулятора..."
for i in $(seq 1 150); do
  [ "$("$adb" -s $dev shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ] && break
  kill -0 $pid 2>/dev/null && [ "$i" -lt 150 ] || { echo "Эмулятор не загрузился:"; tail -5 "$log"; exit 1; }
  sleep 2
done

# движок требует, чтобы в виртуалке не было сети
"$adb" -s $dev shell cmd connectivity airplane-mode enable
"$adb" -s $dev shell svc wifi disable
"$adb" -s $dev shell svc data disable
sleep 10
python3 -B "$ENGINE/tools/clash-replay/export_bionic.py" --adb "$adb" --android-serial $dev
