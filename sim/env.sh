# Общие пути для скриптов sim/ (подключается через source).
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK="${ANDROID_HOME:-$HOME/Android/Sdk}"
if [ -z "${ENGINE:-}" ]; then
  for d in "$ROOT"/../*/; do
    [ -f "$d/tools/clash-replay/clash_sim.py" ] && { ENGINE="$(cd "$d" && pwd)"; break; }
  done
fi
ENGINE="${ENGINE:-}"
NDK="${ANDROID_NDK:-}"
if [ -z "$NDK" ]; then
  for candidate in "$SDK"/ndk/30* "$HOME"/Android/android-ndk-r30*; do
    [ -d "$candidate" ] || continue
    NDK="$candidate"
    break
  done
fi
APK="$ROOT/data/raw/apk/coc-19.32.4.apk"
LOGS="$ROOT/data/interim"
mkdir -p "$LOGS"
