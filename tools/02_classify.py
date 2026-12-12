#!/usr/bin/env python3
"""Классификация форматов файлов из распакованного APK.

Запуск:
    python tools/02_classify.py
    python tools/02_classify.py --root /path/to/project
    python tools/02_classify.py --input /path/to/unpacked --output /path/to/formats.md

Скрипт ничего не распаковывает и не изменяет исходные файлы. Он фиксирует
сигнатуры и диагностические признаки, не пытаясь угадать алгоритм декодирования.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE_SUFFIXES = {".csv", ".sc", ".sclz", ".bin"}


def printable_ratio(data: bytes) -> float:
    if not data:
        return 1.0
    good = sum(byte in (9, 10, 13) or 32 <= byte <= 126 or byte >= 0xC2
               for byte in data)
    return good / len(data)


def classify(data: bytes) -> tuple[str, str]:
    """Возвращает предварительный класс и основание; это не декомпрессор."""
    if data.startswith(b"SCLZ"):
        return "SCLZ signature", "literal magic SCLZ"
    if data.startswith(b"Sig:"):
        return "Supercell Sig: wrapper", "literal prefix Sig:"
    if data.startswith(b"SC"):
        return "SC-prefixed (unknown)", "literal prefix SC"
    if data.startswith(bytes.fromhex("28 b5 2f fd")):
        return "Zstandard frame", "standard Zstandard magic 28 B5 2F FD"
    if data.startswith(b"\x5d\x00\x00"):
        return "LZMA raw candidate", "prefix 5D 00 00; properties/dictionary need parsing"
    if data.startswith(b"\xfd7zXZ\x00"):
        return "XZ/LZMA container", "standard XZ magic"
    if data.startswith(b"BZh"):
        return "bzip2", "standard BZh prefix"
    if data.startswith(b"\x1f\x8b"):
        return "gzip", "standard gzip magic"
    if data.startswith(b"PK\x03\x04"):
        return "ZIP", "standard ZIP local-file header"
    if printable_ratio(data[:256]) > 0.92 and (b"," in data[:256] or b"\n" in data[:256]):
        return "Plain-text/CSV candidate", "mostly printable text with CSV-like delimiters"
    return "Unknown binary", "no recognized signature"


def iter_candidates(input_dir: Path):
    for path in sorted(input_dir.rglob("*")):
        if path.is_file() and (path.suffix.lower() in TABLE_SUFFIXES or
                               path.name.lower().endswith(".csv")):
            yield path


def build_report(input_dir: Path) -> str:
    if not input_dir.exists():
        raise FileNotFoundError(f"Каталог распакованных APK не найден: {input_dir}")

    groups: dict[str, list[dict]] = defaultdict(list)
    for path in iter_candidates(input_dir):
        with path.open("rb") as stream:
            head = stream.read(256)
            stream.seek(0, 2)
            size = stream.tell()
        kind, reason = classify(head)
        groups[kind].append({
            "path": path.relative_to(input_dir).as_posix(),
            "size": size,
            "head": head[:64].hex(" "),
            "reason": reason,
        })

    total = sum(map(len, groups.values()))
    lines = [
        "# Предварительная классификация файлов APK",
        "",
        f"- Каталог: `{input_dir}`",
        f"- Найдено файлов-кандидатов: **{total}**",
        "- Важно: классификация по сигнатурам предварительная; алгоритм декодирования не запускался.",
        "",
    ]
    if not total:
        lines += ["Файлы с поддерживаемыми расширениями не найдены.", ""]
    for kind in sorted(groups):
        items = groups[kind]
        lines += [f"## {kind} — {len(items)}", ""]
        for item in items:
            lines.append(f"- `{item['path']}` — {item['size']} байт")
            lines.append(f"  - Основание: {item['reason']}")
            lines.append(f"  - Первые байты (до 64): `{item['head'] or '(пусто)'}`")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT,
                        help="корень проекта (по умолчанию — корень репозитория)")
    parser.add_argument("--input", type=Path,
                        help="каталог распакованных APK; по умолчанию data/raw/unpacked")
    parser.add_argument("--output", type=Path,
                        help="путь отчёта; по умолчанию data/interim/formats.md")
    args = parser.parse_args()

    input_dir = args.input or args.root / "data" / "raw" / "unpacked"
    output = args.output or args.root / "data" / "interim" / "formats.md"
    report = build_report(input_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(f"Классифицировано файлов: {sum(1 for _ in iter_candidates(input_dir))}")
    print(f"Отчёт: {output}")


if __name__ == "__main__":
    main()
