#!/usr/bin/env python3
"""Render a maximum-level Clan Capital layout over its 50x50 topology."""
from __future__ import annotations

import argparse
import base64
import copy
import csv
import html
import json
import re
import mimetypes
from pathlib import Path
import urllib.parse
import urllib.request

CELL = 16
PAD = 24
DISTRICT_MAX_LEVEL = {
    "capital_peak": 10,
    "barbarian_camp": 5,
    "wizard_valley": 5,
    "balloon_lagoon": 5,
    "builders_workshop": 5,
    "dragon_cliffs": 5,
    "golem_quarry": 5,
    "skeleton_park": 4,
    "goblin_mines": 4,
}
COLORS = {
    "grass": "#789B62",
    "deployment_zone": "#D6B64B",
    "water": "#4D8EAD",
    "bridge": "#C7A875",
    "mountain": "#737B83",
    "impassable_bush": "#49623C",
    "rail": "#A77D56",
    "hole": "#30363D",
    "locked_ruin": "#8D739F",
}
DATA_ROOT = "https://raw.githubusercontent.com/Enjoyop2/Clash-of-Clans-data-assets/26587c9757d9535ce568b651de28e1196ff90b94/"
DUMP = DATA_ROOT + "ALL_LEVELS/"
LOGIC = DATA_ROOT + "v18.200.9/logic/"


def table_records(path: Path, level_column: str) -> list[dict[str, str]]:
    """One record per object; continuation rows determine that object's max level."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    records: list[dict[str, str]] = []
    for row in rows[1:]:  # CSV's second physical row contains column types.
        name = row.get("Name", "").strip()
        value = row.get(level_column, "").strip()
        if name:
            records.append({**row, "_max_level": str(int(value or 1))})
        elif records and value:
            records[-1]["_max_level"] = str(max(int(records[-1]["_max_level"]), int(value)))
    return records


def load_level(topology: dict, override: Path | None) -> dict:
    if override:
        return json.loads(override.read_text(encoding="utf-8"))
    url = DUMP + urllib.parse.quote(topology["source"]["level"])
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.loads(response.read())


def footprint(records: list[dict[str, str]], data_id: int, class_id: int) -> tuple[int, int, str]:
    index = data_id - class_id * 1_000_000
    if not 0 <= index < len(records):
        return 1, 1, f"#{data_id}"
    row = records[index]
    return max(1, int(row.get("Width") or 1)), max(1, int(row.get("Height") or 1)), row.get("Name") or f"#{data_id}"


def apply_max_levels(level: dict, buildings: list[dict[str, str]], traps: list[dict[str, str]], district_cap: int) -> dict:
    result = copy.deepcopy(level)
    for key, records, class_id in (("buildings", buildings, 63), ("traps", traps, 67)):
        for item in result.get(key, []):
            index = int(item["data"]) - class_id * 1_000_000
            if not 0 <= index < len(records):
                raise ValueError(f"Unknown {key[:-1]} data ID: {item['data']}")
            table_max = int(records[index]["_max_level"])
            effective_max = min(table_max, district_cap)
            item["lvl"] = effective_max - 1  # Level 1 is encoded as lvl=0 in level JSON.
    return result


def asset_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def asset_href(asset_root: Path, output_dir: Path, category: str, name: str) -> str:
    """Return a self-contained data URI so the exported SVG has no sidecar dependency."""
    folder = asset_root / category
    slug = asset_slug(name)
    candidates = [folder / f"{slug}{suffix}" for suffix in (".png", ".webp", ".jpg", ".jpeg", ".svg")]
    candidates.append(folder / "_placeholder.svg")
    candidate = next((path for path in candidates if path.is_file()), None)
    if candidate is None:
        return ""
    mime = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(candidate.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def render(topology: dict, level: dict, buildings: list[dict[str, str]], traps: list[dict[str, str]], district_cap: int, asset_root: Path, output_dir: Path) -> tuple[str, tuple[int, int]]:
    cells = topology["map"]["cells"]
    width, height = topology["map"]["width"], topology["map"]["height"]
    board_w, board_h = width * CELL, height * CELL
    x0, y0 = PAD, PAD + 52
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{board_w + PAD * 2}" height="{board_h + PAD * 2 + 88}" viewBox="0 0 {board_w + PAD * 2} {board_h + PAD * 2 + 88}">',
        '<rect width="100%" height="100%" fill="#F3F5F2"/>',
        f'<text x="{PAD}" y="29" font-family="Arial,sans-serif" font-size="20" font-weight="700" fill="#26352B">{html.escape(topology["district"].replace("_", " ").title())} — max-level layout</text>',
        f'<text x="{PAD}" y="45" font-family="Arial,sans-serif" font-size="10" fill="#58665D">District cap {district_cap} · buildings {len(level.get("buildings", []))} · traps {len(level.get("traps", []))}</text>',
        f'<rect x="{x0-1}" y="{y0-1}" width="{board_w+2}" height="{board_h+2}" fill="#fff" stroke="#34443A" stroke-width="1"/>',
        f'<g transform="rotate(90 {x0 + board_w/2:g} {y0 + board_h/2:g})">',
    ]
    for y, row in enumerate(cells):
        for x, kind in enumerate(row):
            fill = COLORS[kind]
            stroke = "#5E7D50" if kind == "grass" else "#26352B"
            parts.append(
                f'<rect x="{x0+x*CELL}" y="{y0+y*CELL}" width="{CELL}" height="{CELL}" '
                f'fill="{fill}" stroke="{stroke}" stroke-opacity=".35" stroke-width=".35"/>'
            )

    for item in level.get("buildings", []):
        w, h, name = footprint(buildings, int(item["data"]), 63)
        x, y = int(item["x"]), int(item["y"])
        px, py = x0 + x * CELL, y0 + y * CELL
        is_wall = name.lower() == "wall" or int(item["data"]) == 63000002
        fill = "#343B42" if is_wall else "#E7EAF0"
        stroke = "#111820" if is_wall else "#244C79"
        title = f'{html.escape(name)} L{int(item["lvl"])+1} ({w}×{h}) at ({x},{y})'
        parts.append(
            f'<rect x="{px+0.7:g}" y="{py+0.7:g}" width="{w*CELL-1.4:g}" height="{h*CELL-1.4:g}" '
            f'rx="1.5" fill="{fill}" fill-opacity=".92" stroke="{stroke}" stroke-width="1.1">'
            f'<title>{title}</title></rect>'
        )
        if not is_wall:
            href = asset_href(asset_root, output_dir, "buildings", name)
            if href:
                parts.append(
                    f'<image href="{href}" x="{px+1:g}" y="{py+1:g}" width="{w*CELL-2:g}" height="{h*CELL-2:g}" '
                f'preserveAspectRatio="xMidYMid meet"><title>{title}</title></image>'
            )

    for item in level.get("traps", []):
        w, h, name = footprint(traps, int(item["data"]), 67)
        x, y = int(item["x"]), int(item["y"])
        px, py = x0 + x * CELL, y0 + y * CELL
        title = f'{html.escape(name)} L{int(item["lvl"])+1} ({w}×{h}) at ({x},{y})'
        parts.append(
            f'<rect x="{px+1:g}" y="{py+1:g}" width="{w*CELL-2:g}" height="{h*CELL-2:g}" '
            f'rx="3" fill="#D75C43" fill-opacity=".35" stroke="#702D24" stroke-width="1.3" stroke-dasharray="2 1">'
            f'<title>{title}</title></rect>'
        )
        href = asset_href(asset_root, output_dir, "traps", name)
        if href:
            parts.append(
                f'<image href="{href}" x="{px+1:g}" y="{py+1:g}" width="{w*CELL-2:g}" height="{h*CELL-2:g}" '
            f'preserveAspectRatio="xMidYMid meet"><title>{title}</title></image>'
        )

    zone = [(x, y) for y, row in enumerate(cells) for x, kind in enumerate(row) if kind == "deployment_zone"]
    placed_buildings = level.get("buildings", [])
    if not zone or not placed_buildings:
        raise ValueError("Cannot select a deployment cell: topology zone or buildings are empty")
    _, deploy_cell, _ = min(
        (abs(x - int(b["x"])) + abs(y - int(b["y"])), (x, y), b)
        for x, y in zone for b in placed_buildings
    )
    dx, dy = deploy_cell
    cx, cy = x0 + (dx + 0.5) * CELL, y0 + (dy + 0.5) * CELL
    parts.append(
        f'<circle cx="{cx:g}" cy="{cy:g}" r="5.2" fill="#F5F7FF" stroke="#1D4ED8" stroke-width="2.2">'
        f'<title>Selected valid deployment cell ({dx},{dy})</title></circle>'
    )
    parts.append(
        f'<path d="M {cx-8:g} {cy:g} H {cx+8:g} M {cx:g} {cy-8:g} V {cy+8:g}" '
        'stroke="#1D4ED8" stroke-width="1.5"/>'
    )
    parts.append("</g>")
    parts.append(
        f'<text x="{PAD}" y="{y0+board_h+25}" font-family="Arial,sans-serif" font-size="10" fill="#34443A">'
        'Blue outlines: buildings · dark blocks: walls · red dashed: traps · gold: initial deployment zone</text>'
    )
    parts.append(
        f'<text x="{PAD}" y="{y0+board_h+42}" font-family="Arial,sans-serif" font-size="9" fill="#718077">'
        'Object tooltips show max level, footprint and source coordinate. Map rotated 90° clockwise.</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n", deploy_cell


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--district", default="golem_quarry", choices=sorted(DISTRICT_MAX_LEVEL))
    parser.add_argument("--logic-dir", type=Path, help="local v18.200.9 logic CSV directory; downloads pinned tables if omitted")
    parser.add_argument("--level", type=Path, help="optional local starting_<district>.json")
    parser.add_argument("--output", type=Path, help="output SVG; defaults to viz/<district>_max_layout.svg")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    topology = json.loads((root / "district_topologies" / f"{args.district}_topology.json").read_text(encoding="utf-8"))
    source_level = load_level(topology, args.level)
    logic = args.logic_dir or root / "data/interim/layout_logic_v18.200.9"
    logic.mkdir(parents=True, exist_ok=True)
    for filename in ("capital_buildings.csv", "capital_traps.csv"):
        table_path = logic / filename
        if not table_path.is_file():
            with urllib.request.urlopen(LOGIC + filename, timeout=60) as response:
                table_path.write_bytes(response.read())
    buildings = table_records(logic / "capital_buildings.csv", "BuildingLevel")
    traps = table_records(logic / "capital_traps.csv", "Level")
    district_cap = DISTRICT_MAX_LEVEL[args.district]
    level = apply_max_levels(source_level, buildings, traps, district_cap)
    output = args.output or root / "viz" / f"{args.district}_max_layout.svg"
    output.parent.mkdir(parents=True, exist_ok=True)
    asset_root = root / "assets/capital"
    svg, deploy_cell = render(topology, level, buildings, traps, district_cap, asset_root, output.parent)
    output.write_text(svg, encoding="utf-8")
    print(f"Generated: {output}")
    print(f"District max level: {district_cap}")
    print(f"Buildings: {len(level.get('buildings', []))}; traps: {len(level.get('traps', []))}; obstacles: {len(level.get('obstacles', []))}")
    print("Applied max levels to every building and trap (object-specific cap, bounded by district cap).")
    print(f"Selected deployment cell: x={deploy_cell[0]}, y={deploy_cell[1]} (valid deployment_zone)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
