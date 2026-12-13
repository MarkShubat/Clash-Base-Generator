#!/usr/bin/env bash
# Что уже есть для запуска движка. Запуск из корня проекта:
#   bash sim/check_env.sh [папка_движка]
engine="${1:-../clash-battle-engine}"
sdk="${ANDROID_HOME:-$HOME/Android/Sdk}"
show() { if [ -n "$2" ]; then echo "OK   $1: $2"; else echo "НЕТ  $1"; fi; }

show "движок"   "$(git -C "$engine" log -1 --format=%h 2>/dev/null)"
show "python"   "$(python3 -c 'import sys; v=sys.version_info; v>=(3,11) and print("%d.%d"%v[:2])' 2>/dev/null)"
show "docker"   "$(docker info --format '{{.ServerVersion}}' 2>/dev/null)"
show "kvm"      "$([ -r /dev/kvm ] && [ -w /dev/kvm ] && echo /dev/kvm)"
show "adb"      "$(command -v adb || ls "$sdk/platform-tools/adb" 2>/dev/null)"
show "emulator" "$(command -v emulator || ls "$sdk/emulator/emulator" 2>/dev/null)"
show "ndk r30"  "$(ls -d "${ANDROID_NDK:-$HOME/Android/android-ndk-r30}"* "$sdk"/ndk/30* 2>/dev/null | head -1)"
show "SELinux"  "$(getenforce 2>/dev/null)"
show "свободно" "$(df -h --output=avail . | tail -1 | tr -d ' ')"
