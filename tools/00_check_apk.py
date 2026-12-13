#!/usr/bin/env python3
"""Проверяет, что скачан именно тот APK, под который собран движок.

    python tools/00_check_apk.py                 # data/raw/apk/coc-19.32.4.apk
    python tools/00_check_apk.py путь/к/файлу
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    expected = json.loads((ROOT / "config" / "game_version.json").read_text(encoding="utf-8"))["apks"][0]
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw" / "apk" / expected["file"]
    if not path.is_file():
        sys.exit(f"Нет файла: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    print(f"sha256: {digest.hexdigest()}")
    if digest.hexdigest() != expected["sha256"]:
        sys.exit(f"НЕ ТОТ ФАЙЛ. Ожидался {expected['sha256']}")
    print("OK: это нужный APK")


if __name__ == "__main__":
    main()
