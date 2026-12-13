#!/usr/bin/env python3
"""Пункт 1.1: инвентаризация и распаковка APK.

    python tools/01_inventory.py                  # берёт CoC.apk из корня
    python tools/01_inventory.py a.apk b.apk      # split-APK: все части

Пишет data/interim/inventory.json, data/interim/summary.txt,
config/game_version.json и распаковывает APK в data/raw/unpacked/<имя apk>/.
"""
import argparse
import collections
import datetime
import hashlib
import json
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def manifest_version(data):
    """versionName и versionCode из бинарного AndroidManifest.xml (AXML)."""
    strings, pos = [], 8
    while pos + 8 <= len(data):
        kind, header, size = struct.unpack_from("<HHI", data, pos)
        if size < 8:
            break
        if kind == 0x0001:  # пул строк
            count, _, flags, start, _ = struct.unpack_from("<5I", data, pos + 8)
            utf8 = bool(flags & 0x100)
            for off in struct.unpack_from(f"<{count}I", data, pos + header):
                p = pos + start + off
                if utf8:
                    p += 2 if data[p] & 0x80 else 1  # длина в символах
                    n = data[p]
                    p += 1
                    if n & 0x80:
                        n = ((n & 0x7F) << 8) | data[p]
                        p += 1
                    strings.append(data[p:p + n].decode("utf-8", "replace"))
                else:
                    n = struct.unpack_from("<H", data, p)[0]
                    p += 2
                    if n & 0x8000:
                        n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]
                        p += 2
                    strings.append(data[p:p + 2 * n].decode("utf-16-le", "replace"))
        elif kind == 0x0102:  # открывающий тег
            ext = pos + header
            name, attr_start, attr_size, attr_count = struct.unpack_from("<IHHH", data, ext + 4)
            if strings[name] == "manifest":
                out = {}
                for i in range(attr_count):
                    a = ext + attr_start + i * attr_size
                    _, key, raw, _, _, dtype, value = struct.unpack_from("<IIIHBBI", data, a)
                    if strings[key] in ("versionName", "versionCode"):
                        if raw != 0xFFFFFFFF:
                            out[strings[key]] = strings[raw]
                        elif dtype in (0x10, 0x11):
                            out[strings[key]] = value
                return out
        pos += size
    return {}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def scan(apk, unpack_dir):
    """Список записей APK; файлы распаковываются в unpack_dir."""
    entries = []
    with zipfile.ZipFile(apk) as z:
        for info in z.infolist():
            data = b""
            if not info.is_dir():
                target = Path(z.extract(info, unpack_dir))
                data = target.read_bytes()
            entries.append({
                "apk": Path(apk).name,
                "path": info.filename,
                "size": info.file_size,
                "sha256": hashlib.sha256(data).hexdigest(),
                "head": data[:16].hex(),
                "is_dir": info.is_dir(),
            })
    return entries


def summarize(entries):
    files = [e for e in entries if not e["is_dir"]]
    lines = [f"Записей в APK: {len(entries)} (файлов: {len(files)})", "", "Нативные библиотеки:"]
    libs = [e for e in files if e["path"].startswith("lib/") and e["path"].endswith(".so")]
    lines += [f"  {e['path']}  {e['size']}" for e in libs] or ["  нет"]
    if not any(e["path"].endswith("/libg.so") for e in libs):
        lines.append("  ВНИМАНИЕ: libg.so не найдена (возможно, нужна ещё одна часть split-APK)")

    dirs = collections.Counter("/".join(e["path"].split("/")[:-1][:2]) or "." for e in files)
    lines += ["", "Файлов по папкам:"]
    lines += [f"  {d}  {n}" for d, n in sorted(dirs.items()) if not d.startswith("res/")]

    tables = [e for e in files if e["path"].lower().endswith(".csv")]
    lines += ["", f"CSV-файлы ({len(tables)}): путь, размер, первые 8 байт"]
    lines += [f"  {e['path']}  {e['size']}  {e['head'][:16]}" for e in sorted(tables, key=lambda e: e["path"])]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("apk", nargs="*", default=[str(ROOT / "CoC.apk")])
    ap.add_argument("--root", type=Path, default=ROOT, help="корень для data/ и config/")
    args = ap.parse_args()
    for p in args.apk:
        if not Path(p).is_file():
            sys.exit(f"Нет файла: {p}")

    interim = args.root / "data" / "interim"
    interim.mkdir(parents=True, exist_ok=True)
    (args.root / "config").mkdir(parents=True, exist_ok=True)

    entries, apks, version = [], [], {}
    for p in args.apk:
        print(f"Читаю {p} ...")
        entries += scan(p, args.root / "data" / "raw" / "unpacked" / Path(p).stem)
        apks.append({"file": Path(p).name, "size": Path(p).stat().st_size, "sha256": sha256_file(p)})
        with zipfile.ZipFile(p) as z:
            if not version and "AndroidManifest.xml" in z.namelist():
                version = manifest_version(z.read("AndroidManifest.xml"))

    game = {
        "version_name": version.get("versionName"),
        "version_code": version.get("versionCode"),
        "date": datetime.date.today().isoformat(),
        "apks": apks,
        "libg": [{"path": e["path"], "size": e["size"], "sha256": e["sha256"]}
                 for e in entries if e["path"].endswith("/libg.so")],
    }
    (args.root / "config" / "game_version.json").write_text(json.dumps(game, indent=2) + "\n", encoding="utf-8")
    (interim / "inventory.json").write_text(json.dumps(entries, indent=1) + "\n", encoding="utf-8")
    summary = f"Версия: {game['version_name']} (code {game['version_code']})\n" + summarize(entries)
    (interim / "summary.txt").write_text(summary, encoding="utf-8")
    print(f"Готово. Записей: {len(entries)}. Версия: {game['version_name']}")
    for lib in game["libg"]:
        print(f"{lib['path']}  {lib['sha256']}")
    if not game["libg"]:
        print("ВНИМАНИЕ: libg.so не найдена")
    print(f"Сводка: {interim / 'summary.txt'}")


if __name__ == "__main__":
    main()
