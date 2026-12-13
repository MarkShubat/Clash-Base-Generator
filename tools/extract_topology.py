#!/usr/bin/env python3
"""Восстановление топологии района (50x50) из дампа Enjoyop2/Clash-of-Clans-data-assets.
Запуск: python extract_topology.py <dump_dir> <version> <level_json> <district_name> <out.json>
Только чтение и парсинг, ничего тяжёлого."""

import csv, json, sys, collections

N = 50
LOCKED_RUIN_DISTRICTS = {
    "skeleton_park",
    "goblin_mines",
}  # по инструкции; в Golem Quarry руины 5 ур. не закрытые (сверено с PDF)
LOCKED_RUIN_LEVEL = 5  # закрытые руины = RequiredHallLevel 5 (см. инструкцию)

DISTRICT_TABLE_NAMES = {
    "capital_peak": "CapitalPeakDistrict",
    "barbarian_camp": "BarbarianCampDistrict",
    "wizard_valley": "WizardValleyDistrict",
    "balloon_lagoon": "BalloonLagoonDistrict",
    "builders_workshop": "BuilderWorkshopDistrict",
    "dragon_cliffs": "DragonCliffDistrict",
    "golem_quarry": "GolemQuarryDistrict",
    "skeleton_park": "SkeletonParkDistrict",
    "goblin_mines": "GoblinMinesDistrict",
}


def load_table(path):
    rows = list(csv.reader(open(path, encoding="utf-8")))
    head, recs, cur = rows[0], [], None
    for r in rows[2:]:  # строка 2 = типы
        d = dict(zip(head, r))
        if r and r[0]:
            cur = d
            cur["_rows"] = [d]
            recs.append(cur)
        elif cur is not None:  # продолжение записи
            cur["_rows"].append(d)
    return recs


def classify(o):
    """Тип поверхности по записи capital_obstacles.csv."""
    n = o["Name"].lower()
    if n.startswith("rail"):
        return "rail"
    if "bridge" in n:
        return "bridge"
    if n.startswith("river cave"):
        return "water"  # устья реки; в PDF сообщества — вода
    if o["IsWater"] == "TRUE":
        return "water"
    if n.startswith("mountain"):
        return "mountain"
    if n == "fence":
        return "impassable_bush"  # в PDF сообщества: «spiky walls» (Skeleton Park)
    if n.startswith("quarry"):
        return "hole"  # «Holes» (Golem Quarry), PDF сообщества
    return None  # деревья, могилы, прочий декор


PRIORITY = [
    "grass",
    "water",
    "locked_ruin",
    "mountain",
    "hole",
    "impassable_bush",
    "rail",
    "bridge",
]


def main(dump, ver, level, district, out):
    logic = f"{dump}/{ver}/logic/"
    obst = load_table(logic + "capital_obstacles.csv")
    ruins = load_table(logic + "capital_ruins.csv")
    builds = {r["Name"]: r for r in load_table(logic + "capital_buildings.csv")}
    districts = load_table(logic + "capital_districts.csv")
    # DeployArea расширяется во все стороны на этот отступ (сверено с игрой по Barbarian Camp)
    margin = next(
        int(r["NumberValue"])
        for r in load_table(logic + "globals.csv")
        if r["Name"] == "CAPITAL_BUILDING_NO_DEPLOY_MARGIN"
    )
    j = json.load(open(level))
    placed = []  # (type, x, y, w, h, src)
    skipped = collections.Counter()
    for o in j["obstacles"]:
        rec = obst[o["data"] - 65000000]
        t = classify(rec)
        if t is None:
            skipped[rec["Name"]] += 1
            continue
        placed.append(
            (t, o["x"], o["y"], int(rec["Width"]), int(rec["Height"]), rec["Name"])
        )
    for c in j["compounds"]:
        rec = ruins[c["data"] - 62000000]
        if (
            district not in LOCKED_RUIN_DISTRICTS
            or rec["Name"].startswith("Deco")
            or int(rec["RequiredHallLevel"] or 0) != LOCKED_RUIN_LEVEL
        ):
            continue
        for it in rec["_rows"]:
            b = builds[it["CapitalBuilding"]]
            placed.append(
                (
                    "locked_ruin",
                    c["x"] + int(it["BuildingX"]),
                    c["y"] + int(it["BuildingY"]),
                    int(b["Width"]),
                    int(b["Height"]),
                    f"{rec['Name']}/{it['CapitalBuilding']}",
                )
            )
    grid = [["grass"] * N for _ in range(N)]
    owner = [[None] * N for _ in range(N)]
    issues = []
    for t, x, y, w, h, src in placed:
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                if not (0 <= xx < N and 0 <= yy < N):
                    issues.append(f"out_of_bounds {src} cell({xx},{yy})")
                    continue
                prev = grid[yy][xx]
                if prev != "grass" and prev != t:
                    issues.append(
                        f"overlap {prev}+{t} at ({xx},{yy}) [{owner[yy][xx]} vs {src}]"
                    )
                if prev == "grass" or PRIORITY.index(t) > PRIORITY.index(prev):
                    grid[yy][xx] = t
                    owner[yy][xx] = src

    # DeployArea is the permanent initial safe deployment area.
    # Union every non-empty rectangle in the district record, including
    # continuation rows; do not filter by RequiredCapitalHallLevels.
    district_table_name = DISTRICT_TABLE_NAMES.get(district)
    district_record = next(
        (r for r in districts if r["Name"] == district_table_name), None
    )
    if district_record is None:
        raise ValueError(f"No capital_districts.csv record for {district!r}")
    deployment_cells = set()
    for row in district_record["_rows"]:
        fields = (
            row["DeployAreaX"], row["DeployAreaY"],
            row["DeployAreaWidth"], row["DeployAreaHeight"],
        )
        if not all(value.strip() for value in fields):
            continue
        x, y, w, h = map(int, fields)
        for yy in range(max(0, y - margin), min(N, y + h + margin)):
            for xx in range(max(0, x - margin), min(N, x + w + margin)):
                deployment_cells.add((xx, yy))

    deployment_added = 0
    deployment_covered = collections.Counter()
    for xx, yy in deployment_cells:
        if grid[yy][xx] == "grass":
            grid[yy][xx] = "deployment_zone"
            deployment_added += 1
        else:
            deployment_covered[grid[yy][xx]] += 1

    result = {
        "district": district,
        "source": {"dump_version": ver, "level": level.split("/")[-1]},
        "coordinate_hypothesis": "Исходные координаты дампа: x вправо, y вниз; cells[y][x]; без поворота",
        "map": {"width": N, "height": N, "cells": grid},
        "legend": {
            "grass": "Обычная поверхность",
            "deployment_zone": "Исходная безопасная зона высадки",
            "water": "Вода",
            "bridge": "Мостик",
            "mountain": "Гора",
            "impassable_bush": "Непроходимые кусты",
            "rail": "Рельсы",
            "hole": "Дыра (только Golem Quarry)",
            "locked_ruin": "Закрытая руина",
        },
    }
    json.dump(result, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=4)
    open(out, "a", encoding="utf-8").write("\n")
    cnt = collections.Counter(c for row in grid for c in row)
    print("cells:", dict(cnt))
    print("skipped (excluded decor):", dict(skipped))
    print("deployment cells:", len(deployment_cells))
    print("deployment added:", deployment_added)
    print("deployment covered by terrain:", dict(deployment_covered))
    print("issues:", len(issues))
    [print("  ", i) for i in issues[:40]]
    return grid


if __name__ == "__main__":
    main(*sys.argv[1:6])
