#!/usr/bin/env python3
"""Карта базы с клетками высадки из рецепта, повёрнутая как в игре.

    python3 tools/draw_attack.py scenarios/golem_quarry/single_golem.json
"""
import argparse
import base64
from pathlib import Path

import layout

ROOT = layout.ROOT
CELL = 18
COLORS = {"grass": "#789b62", "deployment_zone": "#d6b64b", "water": "#4d8ead", "bridge": "#c7a875",
          "mountain": "#737b83", "impassable_bush": "#49623c", "rail": "#a77d56", "hole": "#30363d",
          "locked_ruin": "#8d739f"}


def screen(x, y, width=1, height=1):
    """Клетки источника -> левый верхний угол на экране (поворот на 90° по часовой)."""
    return (50 - y - height) * CELL, x * CELL


def draw(board, recipe):
    district = board["board"]["id"]
    slug = layout.DISTRICTS[district][0]
    cells = layout.read_json(ROOT / f"district_topologies/{slug}_topology.json")["map"]["cells"]
    catalog = layout.definitions()
    size = 50 * CELL
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">']
    sprites = {}
    for item in board["board"]["items"]:
        definition = catalog[item["key"]]
        if item["key"] not in sprites:
            folder = "buildings" if definition["kind"] == "building" else "traps"
            data = (ROOT / f"assets/capital/{folder}/{definition['asset']}.svg").read_bytes()
            sprites[item["key"]] = f"s{len(sprites)}"
            out.append(f'<symbol id="{sprites[item["key"]]}" viewBox="0 0 100 100">'
                       f'<image width="100" height="100" href="data:image/svg+xml;base64,'
                       f'{base64.b64encode(data).decode()}"/></symbol>')
    for y in range(50):
        for x in range(50):
            px, py = screen(x, y)
            out.append(f'<rect x="{px}" y="{py}" width="{CELL}" height="{CELL}" fill="{COLORS[cells[y][x]]}" '
                       f'stroke="#24372a" stroke-opacity=".25"/>')
    for item in board["board"]["items"]:
        definition = catalog[item["key"]]
        width, height = definition["width"], definition["height"]
        px, py = screen(item["x"], item["y"], width, height)
        out.append(f'<use href="#{sprites[item["key"]]}" x="{px}" y="{py}" '
                   f'width="{height * CELL}" height="{width * CELL}"/>')
    for x, y in sorted(layout.red_zone(board["board"]["items"])):
        if 0 <= x < 50 and 0 <= y < 50 and cells[y][x] == "deployment_zone":
            px, py = screen(x, y)
            out.append(f'<rect x="{px}" y="{py}" width="{CELL}" height="{CELL}" fill="#c01c28" fill-opacity=".45"/>')
    drops = {}
    for order in recipe["orders"]:
        drops.setdefault((order["x"], order["y"]), []).append(order["card"])
    for number, ((x, y), names) in enumerate(drops.items(), 1):
        px, py = screen(x, y)
        cx, cy = px + CELL / 2, py + CELL / 2
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{CELL}" fill="none" stroke="#e01b24" stroke-width="4"/>'
                   f'<rect x="{px}" y="{py}" width="{CELL}" height="{CELL}" fill="#e01b24"/>'
                   f'<text x="{min(max(cx, 90), size - 90)}" y="{cy - CELL - 6}" text-anchor="middle" '
                   f'font-family="sans-serif" font-size="18" font-weight="bold" fill="#fff" stroke="#000" '
                   f'stroke-width="4" paint-order="stroke">{number}: x={x} y={y}</text>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("--base", type=Path, default=ROOT / "examples/golem_quarry/valid.board.json")
    parser.add_argument("--out", type=Path, help="по умолчанию рядом с рецептом, .svg")
    args = parser.parse_args()
    board = layout.engine_board(layout.read_json(args.base))
    out = args.out or args.recipe.with_suffix(".svg")
    out.write_text(draw(board, layout.read_json(args.recipe)), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
