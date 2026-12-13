#!/usr/bin/env python3
"""Препятствия всех районов из тех же файлов уровней, что и топология.

Пишет data/processed/obstacles.json: {slug: [{type, x, y}]}, type = data - 65000000.
"""
import json
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DUMP = ("https://raw.githubusercontent.com/Enjoyop2/Clash-of-Clans-data-assets/"
        "26587c9757d9535ce568b651de28e1196ff90b94/ALL_LEVELS/")


def main():
    result = {}
    for path in sorted((ROOT / "district_topologies").glob("*_topology.json")):
        topology = json.loads(path.read_bytes())
        url = DUMP + urllib.parse.quote(topology["source"]["level"])
        with urllib.request.urlopen(url, timeout=60) as response:
            level = json.load(response)
        result[topology["district"]] = [
            {"type": o["data"] - 65_000_000, "x": o["x"], "y": o["y"]} for o in level["obstacles"]
        ]
    out = ROOT / "data/processed/obstacles.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [f'  "{slug}": {json.dumps(items, separators=(",", ":"))}' for slug, items in result.items()]
    out.write_text("{\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8")
    print(f"{out.relative_to(ROOT)}: " + ", ".join(f"{k} {len(v)}" for k, v in result.items()))


if __name__ == "__main__":
    main()
