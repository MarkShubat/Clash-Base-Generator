#!/usr/bin/env python3
"""Render district topology JSON files as clean, rotated SVG maps.

Examples:
  python generate_topology_svg.py
  python generate_topology_svg.py --input district_topologies/skeleton_park_topology.json
  python generate_topology_svg.py --input district_topologies --output-dir district_svgs

Only source-coordinate topology JSON files are read. The legacy turned_90
folder is deliberately excluded. Rotation is applied to SVG output only.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import re
import sys

CELL = 16
BOARD_PADDING = 18
HEADER_HEIGHT = 72
LEGEND_GAP = 28
LEGEND_ROW_HEIGHT = 24
FOOTER_HEIGHT = 28

# Restrained terrain palette; grass uses two close shades for a checkerboard.
COLORS = {
    "grass": ("#789B62", "#82A66B"),
    "deployment_zone": ("#E7C75B", "#B99A36"),
    "water": ("#5B9DB8", "#356F91"),
    "bridge": ("#C7A875", "#A98755"),
    "mountain": ("#858B91", "#626B73"),
    "impassable_bush": ("#526D43", "#3F5735"),
    "rail": ("#B58B63", "#896746"),
    "hole": ("#343B42", "#22282E"),
    "locked_ruin": ("#9A83A9", "#796487"),
}

LABELS = {
    "grass": "Grass",
    "deployment_zone": "Initial Deployment Zone",
    "water": "Water",
    "bridge": "Bridge",
    "mountain": "Mountain",
    "impassable_bush": "Impassable Bush",
    "rail": "Rail",
    "hole": "Hole",
    "locked_ruin": "Locked Ruin",
}


def slug(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip())
    return value.strip("_-").lower() or "district"


def find_inputs(source: Path) -> list[Path]:
    if source.is_file():
        if source.suffix.lower() != ".json":
            raise ValueError(f"Input file is not JSON: {source}")
        if "turned_90" in source.parts:
            raise ValueError("Legacy turned_90 files are intentionally excluded")
        return [source]
    if not source.is_dir():
        raise FileNotFoundError(f"Input path does not exist: {source}")
    return sorted(
        p for p in source.glob("*_topology.json")
        if p.is_file() and "turned_90" not in p.parts
    )


def load_topology(path: Path) -> tuple[str, list[list[str]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    district = str(data.get("district") or path.stem.replace("_topology", ""))
    map_data = data.get("map") or {}
    cells = map_data.get("cells")
    width = map_data.get("width")
    height = map_data.get("height")
    if not isinstance(cells, list) or not cells or not all(isinstance(row, list) for row in cells):
        raise ValueError(f"{path}: map.cells must be a non-empty 2D array")
    actual_height = len(cells)
    actual_width = len(cells[0])
    if any(len(row) != actual_width for row in cells):
        raise ValueError(f"{path}: map.cells rows have inconsistent widths")
    if width != actual_width or height != actual_height:
        raise ValueError(
            f"{path}: declared map size {width}x{height} does not match "
            f"cells {actual_width}x{actual_height}"
        )
    unknown = sorted({cell for row in cells for cell in row if cell not in COLORS})
    if unknown:
        raise ValueError(f"{path}: unsupported cell type(s): {', '.join(unknown)}")
    return district, cells


def render_svg(district: str, cells: list[list[str]], source_name: str) -> str:
    height = len(cells)
    width = len(cells[0])
    board_w = width * CELL
    board_h = height * CELL
    legend_types = [key for key in LABELS if any(key in row for row in cells)]
    legend_rows = (len(legend_types) + 3) // 4
    svg_w = board_w + BOARD_PADDING * 2
    legend_top = BOARD_PADDING + HEADER_HEIGHT + board_h + LEGEND_GAP
    svg_h = legend_top + legend_rows * LEGEND_ROW_HEIGHT + FOOTER_HEIGHT

    board_x = BOARD_PADDING
    board_y = BOARD_PADDING + HEADER_HEIGHT
    title = html.escape(district.replace("_", " ").title())
    safe_source = html.escape(source_name)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{title} — District Topology</title>',
        '<desc id="desc">A district terrain map rotated 90 degrees clockwise for display. Grass uses a subtle checker pattern.</desc>',
        '<defs><filter id="shadow" x="-10%" y="-10%" width="120%" height="120%"><feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#17212B" flood-opacity="0.16"/></filter></defs>',
        '<rect width="100%" height="100%" fill="#F3F5F2"/>',
        f'<text x="{BOARD_PADDING}" y="34" fill="#24312A" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="22" font-weight="700">{title}</text>',
        f'<text x="{BOARD_PADDING}" y="56" fill="#718077" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="11" letter-spacing="1.3">CLAN CAPITAL  /  DISTRICT TOPOLOGY</text>',
        f'<rect x="{board_x - 1}" y="{board_y - 1}" width="{board_w + 2}" height="{board_h + 2}" rx="4" fill="#FFFFFF" filter="url(#shadow)"/>',
        # SVG uses a y-down coordinate system, so positive 90 degrees is clockwise.
        f'<g transform="rotate(90 {board_x + board_w / 2:g} {board_y + board_h / 2:g})">',
    ]

    for y, row in enumerate(cells):
        for x, cell in enumerate(row):
            palette = COLORS[cell]
            fill = palette[(x + y) & 1] if cell == "grass" else palette[0]
            stroke = "#668B54" if cell == "grass" else palette[1]
            stroke_width = "0.18" if cell == "grass" else "0.42"
            parts.append(
                f'<rect x="{board_x + x * CELL}" y="{board_y + y * CELL}" '
                f'width="{CELL}" height="{CELL}" fill="{fill}" '
                f'stroke="{stroke}" stroke-width="{stroke_width}"/>'
            )
    parts.append("</g>")
    parts.append(
        f'<rect x="{board_x - 1}" y="{board_y - 1}" width="{board_w + 2}" height="{board_h + 2}" '
        'fill="none" stroke="#34443A" stroke-opacity="0.24" stroke-width="1" rx="4"/>'
    )

    parts.append(
        f'<text x="{BOARD_PADDING}" y="{legend_top - 10}" fill="#526158" '
        'font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10" font-weight="700" letter-spacing="1.2">TERRAIN LEGEND</text>'
    )
    col_w = board_w / 4
    for index, cell in enumerate(legend_types):
        col, row = index % 4, index // 4
        x = BOARD_PADDING + col * col_w
        y = legend_top + row * LEGEND_ROW_HEIGHT
        parts.append(
            f'<rect x="{x:g}" y="{y - 11}" width="12" height="12" rx="2" '
            f'fill="{COLORS[cell][0]}" stroke="{COLORS[cell][1]}" stroke-width="0.5"/>'
        )
        parts.append(
            f'<text x="{x + 18:g}" y="{y - 1}" fill="#3F4C44" '
            f'font-family="Inter,Segoe UI,Arial,sans-serif" font-size="10">{LABELS[cell]}</text>'
        )

    footer_y = svg_h - 10
    parts.append(
        f'<text x="{BOARD_PADDING}" y="{footer_y}" fill="#89948D" '
        f'font-family="Inter,Segoe UI,Arial,sans-serif" font-size="8">{width} × {height} CELLS  ·  ROTATED 90° CLOCKWISE  ·  SOURCE: {safe_source}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate polished SVG maps from district topology JSON."
    )
    parser.add_argument(
        "--input", type=Path, default=Path("district_topologies"),
        help="Topology JSON file or directory (default: district_topologies)",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path("district_svgs"),
        help="Directory for generated SVG files (default: district_svgs)",
    )
    args = parser.parse_args()

    try:
        inputs = find_inputs(args.input)
        if not inputs:
            raise ValueError(f"No *_topology.json files found in {args.input}")
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for path in inputs:
            district, cells = load_topology(path)
            output = args.output_dir / f"{slug(district)}.svg"
            output.write_text(
                render_svg(district, cells, path.name), encoding="utf-8"
            )
            print(f"Generated: {output} ({len(cells[0])}x{len(cells)} cells)")
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
