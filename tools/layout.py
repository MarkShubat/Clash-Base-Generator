#!/usr/bin/env python3
"""Проверка расстановки Столицы перед подачей в движок.

    python3 tools/layout.py ФАЙЛ.json [--out board.json]

Принимает board движка ({"kind": "capital", "board": ...}) или авторский план
(clash-playground-village). Лишние и недоступные в районе объекты — ошибка; недостающие только
перечисляются (с --full тоже ошибка). --out пишет board с препятствиями района, только если ошибок нет.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIZE = 50
NO_DEPLOY_MARGIN = 4  # CAPITAL_BUILDING_NO_DEPLOY_MARGIN из globals.csv
# id движка: (имя топологии, максимальный уровень района)
DISTRICTS = {
    "CapitalPeakDistrict": ("capital_peak", 10),
    "BarbarianCampDistrict": ("barbarian_camp", 5),
    "WizardValleyDistrict": ("wizard_valley", 5),
    "BalloonLagoonDistrict": ("balloon_lagoon", 5),
    "BuilderWorkshopDistrict": ("builders_workshop", 5),
    "DragonCliffDistrict": ("dragon_cliffs", 5),
    "GolemQuarryDistrict": ("golem_quarry", 5),
    "SkeletonParkDistrict": ("skeleton_park", 4),
    "GoblinMinesDistrict": ("goblin_mines", 4),
}
# Косметические дома: в источнике лимитов их нет.
UNCOUNTED = ("Large House", "Large House2")
MODES = {"Log Trap": ("se", "sw", "nw", "ne"), "Mine": ("ground", "air"), "Mega Mine": ("ground", "air")}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def definitions():
    catalog = read_json(ROOT / "web/layout-editor/data/object_catalog.json")
    return {item["name"]: item for item in catalog["buildings"] + catalog["traps"]}


def board_of(document):
    """Достаёт (id района, items, obstacles | None) из поддерживаемых форматов."""
    if not isinstance(document, dict):
        raise ValueError("ожидается JSON-объект")
    document = document.get("project", document)
    if document.get("kind") != "capital":
        raise ValueError('ожидается kind = "capital"')
    boards = document.get("boards", [document.get("board")])
    if len(boards) != 1 or not isinstance(boards[0], dict):
        raise ValueError("ожидается ровно один район")
    board = boards[0]
    if board.get("id") not in DISTRICTS:
        raise ValueError(f"неизвестный район: {board.get('id')}")
    if not isinstance(board.get("items"), list) or not board["items"]:
        raise ValueError("пустой или отсутствующий items")
    return board["id"], board["items"], board.get("obstacles")


def district_obstacles(district_id):
    return read_json(ROOT / "data/processed/obstacles.json")[DISTRICTS[district_id][0]]


def count_report(document):
    """(лишние, недостающие) относительно лимитов на уровне ратуши из расстановки."""
    district_id, items, _ = board_of(document)
    slug, cap = DISTRICTS[district_id]
    limits = read_json(ROOT / "data/processed/inventory.json")["districts"][slug]
    levels = [i.get("level") for i in items if isinstance(i, dict) and i.get("key") in ("District Hall", "Capital Hall")]
    hall = levels[0] if levels and type(levels[0]) is int and 1 <= levels[0] <= cap else cap
    used = Counter(i.get("key") for i in items if isinstance(i, dict))
    excess, missing = {}, {}
    for name in sorted(set(limits) | {k for k in used if isinstance(k, str)}):
        if name in UNCOUNTED or (name == "Player House" and slug == "capital_peak"):
            continue
        limit = limits[name][hall - 1] if name in limits else 0
        if used[name] > limit:
            excess[name] = (used[name], limit)
        elif used[name] < limit:
            missing[name] = limit - used[name]
    return excess, missing


def red_zone(items):
    """Клетки, где нельзя высаживаться: отступ вокруг зданий (стены и ловушки его не дают)."""
    catalog = definitions()
    cells = set()
    for item in items:
        definition = catalog[item["key"]]
        if definition["kind"] == "trap" or item["key"] == "Wall":
            continue
        x, y = item["x"], item["y"]
        cells.update((i, j)
                     for i in range(x - NO_DEPLOY_MARGIN, x + definition["width"] + NO_DEPLOY_MARGIN)
                     for j in range(y - NO_DEPLOY_MARGIN, y + definition["height"] + NO_DEPLOY_MARGIN))
    return cells


def validate(document):
    """Проблемы геометрии; пустой список — базу можно отдавать движку (количество — count_report)."""
    try:
        district_id, items, obstacles = board_of(document)
    except ValueError as error:
        return [str(error)]
    slug, cap = DISTRICTS[district_id]
    cells = read_json(ROOT / f"district_topologies/{slug}_topology.json")["map"]["cells"]
    catalog = definitions()
    hall = "Capital Hall" if district_id == "CapitalPeakDistrict" else "District Hall"
    problems, occupied, halls = [], {}, 0

    for index, item in enumerate(items):
        if not isinstance(item, dict) or item.get("key") not in catalog:
            problems.append(f"#{index}: неизвестный объект")
            continue
        key, x, y = item["key"], item.get("x"), item.get("y")
        definition = catalog[key]
        label = f"#{index} {key} ({x},{y})"
        if key in ("Capital Hall", "District Hall"):
            halls += 1
            if key != hall:
                problems.append(f"{label}: в этом районе нужна {hall}")
        maximum = min(definition["maxLevel"], cap)
        level = item.get("level")
        if type(level) is not int or not 1 <= level <= maximum:
            problems.append(f"{label}: уровень {level} вне 1..{maximum}")
        if "mode" in item and item["mode"] not in MODES.get(key, ()):
            problems.append(f"{label}: недопустимый mode {item['mode']}")
        width, height = definition["width"], definition["height"]
        if type(x) is not int or type(y) is not int or not (0 <= x <= SIZE - width and 0 <= y <= SIZE - height):
            problems.append(f"{label}: вне поля")
            continue
        footprint = [(i, j) for i in range(x, x + width) for j in range(y, y + height)]
        others = sorted({occupied[cell] for cell in footprint if cell in occupied})
        if others:
            problems.append(f"{label}: пересекается с #{others[0]}")
        for cell in footprint:
            occupied.setdefault(cell, index)
        blocked = sorted({cells[j][i] for i, j in footprint} - {"grass"})
        if blocked:
            problems.append(f"{label}: стоит на {', '.join(blocked)}")

    if halls != 1:
        problems.append(f"ратуш: {halls}, нужна ровно одна ({hall})")
    # Рельеф в авторских планах нарисован вручную и всё равно заменяется нашим.
    if obstacles is not None and "board" in document:
        def normalized(rows):
            return sorted((o.get("type"), o.get("x"), o.get("y")) for o in rows)
        if normalized(obstacles) != normalized(district_obstacles(district_id)):
            problems.append("obstacles не совпадают с препятствиями района из дампа")
    return problems


def engine_board(document):
    """board-фрагмент запроса native_trial с препятствиями района."""
    district_id, items, _ = board_of(document)
    fields = ("key", "x", "y", "level", "mode")
    return {"kind": "capital", "board": {
        "id": district_id,
        "items": [{name: item[name] for name in fields if name in item} for item in items],
        "obstacles": district_obstacles(district_id),
    }}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("layout", type=Path)
    parser.add_argument("--out", type=Path, help="куда записать board для движка")
    parser.add_argument("--full", action="store_true", help="требовать полный набор объектов")
    args = parser.parse_args()
    document = read_json(args.layout)
    problems = validate(document)
    missing = {}
    try:
        excess, missing = count_report(document)
    except ValueError:
        excess = {}
    problems += [f"{name}: {used} шт., лимит {limit}" for name, (used, limit) in excess.items()]
    if args.full:
        problems += [f"{name}: не хватает {count}" for name, count in missing.items()]
    if problems:
        print(f"НЕВАЛИДНО: проблем {len(problems)}")
        print("\n".join(problems[:20]))
        sys.exit(1)
    result = engine_board(document)
    print(f"OK: {result['board']['id']}, объектов {len(result['board']['items'])}")
    if missing:
        print(f"не расставлено {sum(missing.values())}: " + ", ".join(f"{k} {v}" for k, v in missing.items()))
    if args.out:
        args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
