#!/usr/bin/env bash
# Что уже есть для запуска движка:  bash sim/check_env.sh
source "$(dirname "$0")/env.sh"
show() { if [ -n "$2" ]; then echo "OK   $1: $2"; else echo "НЕТ  $1"; fi; }

show "движок"   "$ENGINE"
show "python"   "$(python3 -c 'import sys; v=sys.version_info; v>=(3,11) and print("%d.%d"%v[:2])' 2>/dev/null)"
show "docker"   "$(docker info --format '{{.ServerVersion}}' 2>/dev/null)"
show "java"     "$(command -v java)"
show "kvm"      "$([ -r /dev/kvm ] && [ -w /dev/kvm ] && echo /dev/kvm)"
show "adb"      "$(ls "$SDK/platform-tools/adb" 2>/dev/null)"
show "emulator" "$(ls "$SDK/emulator/emulator" 2>/dev/null)"
show "ndk r30"  "$NDK"
show "SELinux"  "$(getenforce 2>/dev/null)"
show "userland" "$(ls "$ENGINE/.tools/game-runtime/android-api34-x86_64.tar" 2>/dev/null)"
