#!/usr/bin/env bash
# Ставит Android SDK, эмулятор API 34, NDK r30 и создаёт AVD "clash". Без sudo.
# Принимает лицензии Android SDK. Подробный вывод: data/interim/setup_android.log
set -eu
source "$(dirname "$0")/env.sh"
log="$LOGS/setup_android.log"; : > "$log"
trap 'echo "ОШИБКА. Последние строки лога:"; tail -5 "$log"' ERR
bin="$SDK/cmdline-tools/latest/bin"

if [ ! -x "$bin/sdkmanager" ]; then
  echo "1/3 командные инструменты..."
  tmp="$(mktemp -d)"
  curl -fsSLo "$tmp/clt.zip" https://dl.google.com/android/repository/commandlinetools-linux-14742923_latest.zip 2>>"$log"
  unzip -q "$tmp/clt.zip" -d "$tmp" >>"$log" 2>&1
  mkdir -p "$SDK/cmdline-tools" && mv "$tmp/cmdline-tools" "$SDK/cmdline-tools/latest"
  rm -rf "$tmp"
fi

echo "2/3 пакеты SDK (несколько ГБ, долго)..."
yes | "$bin/sdkmanager" --licenses >>"$log" 2>&1
ndk="$("$bin/sdkmanager" --list 2>>"$log" | grep -o 'ndk;30\.[0-9.]*' | sort -V | tail -1 || true)"
[ -n "$ndk" ] || { echo "NDK 30 нет в списке sdkmanager" | tee -a "$log"; false; }
"$bin/sdkmanager" platform-tools emulator "system-images;android-34;google_apis;x86_64" "$ndk" >>"$log" 2>&1

echo "3/3 виртуальное устройство..."
echo no | "$bin/avdmanager" create avd --force -n clash -k "system-images;android-34;google_apis;x86_64" >>"$log" 2>&1
echo "OK: SDK в $SDK, $ndk"
