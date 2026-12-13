#!/usr/bin/env python3
"""Этап 2.0: принимает ли libg.so 19.32.4 район Столицы и очередь боя Столицы.

Запускать через bash sim/capital_probe.sh. Подробности: data/interim/capital_probe.json.
"""
import argparse
import csv
import json
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/interim"
DUMP = "https://raw.githubusercontent.com/Enjoyop2/Clash-of-Clans-data-assets/26587c9757d9535ce568b651de28e1196ff90b94/ALL_LEVELS/"
ANCHOR = "const char *name = native_chars(&entry->path);\n"
DUMP_LINE = '        fprintf(stderr, "SLOT %d %d %s\\n", entry->slot, entry->kind, name);\n'
PLACE_ATTACKER, CAST_SPELL = 7962, 7495
END_TICK = 600
DISTRICT_MAX_LEVEL = {
    "capital_peak": 10, "barbarian_camp": 5, "wizard_valley": 5,
    "balloon_lagoon": 5, "builders_workshop": 5, "dragon_cliffs": 5,
    "golem_quarry": 5, "skeleton_park": 4, "goblin_mines": 4,
}
# Mountain Golem ищется в таблицах именно того runtime, на котором идёт проба.
SQUAD, UNIT, SPELL = "Mountain Golem Squad", "Mountain Golem", "Capital Lightning"


def patch_source(text):
    """Добавляет в upstream-мост печать номеров таблиц."""
    if text.count(ANCHOR) != 1:
        raise SystemExit("standalone_replay.c изменился: не найдено место для печати таблиц")
    return text.replace(ANCHOR, ANCHOR + DUMP_LINE)


def parse_slots(stderr):
    slots = {}
    for line in stderr.splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0] == "SLOT" and parts[2] == "0":
            slots[parts[3]] = int(parts[1])
    return slots


def read_table(path, table_class):
    """{имя записи: ID}. Строки-продолжения (пустое Name) записей не открывают."""
    with open(path, encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    header, records = rows[0], [row for row in rows[2:] if row and row[0]]
    column = header.index("GlobalID") if "GlobalID" in header else None
    return {row[0]: int(row[column]) if column is not None and row[column]
            else table_class * 1_000_000 + index for index, row in enumerate(records)}


def read_max_levels(path, level_column):
    """Maximum available level per named record; blank-name rows continue prior records."""
    with open(path, encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    levels = {}
    current = None
    for row in rows[1:]:  # CSV's second physical row contains column types.
        name = row.get("Name", "").strip()
        value = row.get(level_column, "").strip()
        if name:
            current = name
            levels[current] = int(value or 1)
        elif current and value:
            levels[current] = max(levels[current], int(value))
    return levels


def apply_object_max_levels(items, table_class, max_levels, reverse_names, district_cap, label):
    for item in items:
        data_id = int(item["data"])
        name = reverse_names.get(data_id)
        if name not in max_levels:
            raise SystemExit(f"Нет max-level записи для {label} {data_id} ({name or 'unknown'})")
        item["lvl"] = min(max_levels[name], district_cap) - 1


def merged_level(home, district):
    """Уровень эталона, в котором объекты деревни заменены объектами района."""
    level = dict(home)
    for key in ("buildings", "obstacles", "traps", "decos", "buildings2", "obstacles2", "traps2", "decos2"):
        level[key] = []
    level.update(district)
    return level


def document(reference, level, commands, end_tick, units=(), spells=(), unit_upgrade_levels=None, spell_upgrade_levels=None):
    """Боевой документ. Upgrade cnt=0 означает уровень 1; cnt=N-1 задаёт уровень N."""
    attacker = dict(reference["attacker"])
    unit_upgrade_levels = unit_upgrade_levels or {}
    spell_upgrade_levels = spell_upgrade_levels or {}
    attacker["units"] = [{"id": item, "cnt": 2} for item in units]
    attacker["unit_upgrades"] = [{"id": item, "cnt": max(0, int(unit_upgrade_levels.get(item, 1)) - 1)} for item in units]
    attacker["spells"] = [{"id": item, "cnt": 2} for item in spells]
    attacker["spell_upgrades"] = [{"id": item, "cnt": max(0, int(spell_upgrade_levels.get(item, 1)) - 1)} for item in spells]
    return {**reference, "level": level, "attacker": attacker, "cmd": commands, "end_tick": end_tick}


def command(kind, data, x, y):
    body = {"base": {"t": 8}, "d": data, "x": x, "y": y}
    if kind == PLACE_ATTACKER:
        body.update(a=False, s=0)
    return {"ct": kind, "c": body}


def aim(topology, buildings):
    """Ближайшая к зданиям клетка зоны высадки и ближайшее к ней здание (нативные единицы)."""
    cells = topology["map"]["cells"]
    zone = [(x, y) for y, row in enumerate(cells) for x, cell in enumerate(row) if cell == "deployment_zone"]
    if not zone:
        raise SystemExit("В топологии нет клеток deployment_zone")
    pairs = ((abs(x - b["x"]) + abs(y - b["y"]), (x, y), (b["x"], b["y"])) for x, y in zone for b in buildings)
    _, cell, target = min(pairs)
    return [value * 512 + 256 for value in cell], [value * 512 + 256 for value in target]


def summarize(result, names):
    frames = result.get("frames", [])
    first = {b["id"]: b for b in frames[0]["buildings"]} if frames else {}
    last = frames[-1]["buildings"] if frames else []
    seen = Counter()
    for frame in result.get("actorFrames", []):
        for data, count in Counter(actor[1] for actor in frame[1]).items():
            seen[data] = max(seen[data], count)
    return {
        "buildings": len(first),
        "classes": sorted({b["dataId"] // 1_000_000 for b in first.values()}),
        "maxHpZero": sum(1 for b in first.values() if not b["maxHp"] or b["maxHp"] < 0),
        "damaged": sum(1 for b in last if b["id"] in first and b["hp"] != first[b["id"]]["hp"]),
        "actors": {names.get(data, str(data)): count for data, count in sorted(seen.items())},
        "stars": result.get("stars"),
        "destruction": result.get("destruction"),
    }


def short(name, row):
    if "error" in row:
        return f"{name}: ОШИБКА {row['error'][:150]}"
    return (f"{name}: зданий {row['buildings']} классы {row['classes']} без HP {row['maxHpZero']} "
            f"повреждено {row['damaged']} юниты {row['actors'] or '-'} {row['stars']}* {row['destruction']}%")


def district_level(topology, override):
    path = Path(override) if override else ROOT / "data/raw/dump" / f"{topology['district']}.json"
    if not path.is_file():
        url = DUMP + urllib.parse.quote(topology["source"]["level"])
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        json.loads(data)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return json.loads(path.read_bytes())


def build_probe_bundle(clash_sim, engine, ndk):
    """Копия готового bundle с пересобранным мостом; форк движка не меняется."""
    source = engine / "tools/clash-replay"
    bundle = engine / ".tools/game-runtime/19.32.4"
    if not (bundle / "lib/libg.so").is_file():
        raise SystemExit("Нет готового runtime: сначала bash sim/verify.sh")
    target, patched = OUT / "capital_bundle", OUT / "capital_src"
    for path in (target, patched):
        shutil.rmtree(path, ignore_errors=True)
    patched.mkdir(parents=True)
    for path in [*source.glob("*.c"), *source.glob("*.h")]:
        shutil.copy(path, patched / path.name)
    main_c = patched / "standalone_replay.c"
    main_c.write_text(patch_source(main_c.read_text(encoding="utf-8")), encoding="utf-8")
    shutil.copytree(bundle, target)
    clash_sim.SOURCE = patched
    clash_sim.build_worker(target, ndk=ndk, library_dir=target / "lib")
    selinux = shutil.which("getenforce")
    if selinux and subprocess.run([selinux], capture_output=True, text=True).stdout.strip() == "Enforcing":
        subprocess.run(["chcon", "-Rt", "container_file_t", str(target)], check=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", required=True, type=Path)
    parser.add_argument("--ndk", required=True, type=Path)
    parser.add_argument("--district", default="golem_quarry")
    parser.add_argument("--level", help="локальный JSON уровня района вместо скачивания из дампа")
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    engine = args.engine.resolve()
    sys.path.insert(0, str(engine / "tools/clash-replay"))
    import clash_sim
    from linux_runtime import linux_worker_command

    OUT.mkdir(parents=True, exist_ok=True)
    topology = json.loads((ROOT / f"district_topologies/{args.district}_topology.json").read_bytes())
    district = district_level(topology, args.level)
    bundle = build_probe_bundle(clash_sim, engine, args.ndk)
    worker = linux_worker_command(archive=engine / ".tools/game-runtime/android-api34-x86_64.tar", bundle=bundle)

    startup = subprocess.run(worker, input=b"QUIT\n", capture_output=True, timeout=180)
    slots = parse_slots(startup.stderr.decode("utf-8", "replace"))
    (OUT / "capital_slots.json").write_text(json.dumps(slots, indent=1), encoding="utf-8")
    capital = {Path(path).stem: slot + 1 for path, slot in slots.items() if Path(path).name.startswith("capital_")}
    print("таблицы:", len(slots), "| классы Столицы:", capital or "нет")
    if capital.get("capital_buildings") != 63 or "capital_characters" not in capital:
        raise SystemExit("Ожидались capital_buildings=63 и capital_characters; см. data/interim/capital_slots.json")
    district_cap = DISTRICT_MAX_LEVEL.get(args.district)
    if district_cap is None:
        raise SystemExit(f"Нет максимального уровня района для {args.district}")

    logic = bundle / "assets/logic"
    tables = {name: read_table(logic / f"{name}.csv", number) for name, number in capital.items()
              if (logic / f"{name}.csv").is_file()}
    characters, spells = tables["capital_characters"], tables.get("capital_spells", {})
    names = {data: name for table in tables.values() for name, data in table.items()}
    golem_candidates = {name: data for name, data in characters.items()
                        if "mountain" in name.lower() and "golem" in name.lower()}
    ids = {SQUAD: characters.get(SQUAD), UNIT: characters.get(UNIT), SPELL: spells.get(SPELL)}
    unknown = sorted({item["data"] for key in ("buildings", "traps") for item in district.get(key, [])
                      if item["data"] not in names})
    print("Район:", args.district, "| максимальный уровень:", district_cap)
    print("Mountain Golem candidates:", golem_candidates or "нет в capital_characters")
    print("ID:", ids, "| неизвестных объектов района:", len(unknown))
    if not ids[SQUAD] or not ids[UNIT]:
        raise SystemExit("В capital_characters не найдены точные записи Mountain Golem Squad / Mountain Golem; см. candidates выше")

    building_max = read_max_levels(logic / "capital_buildings.csv", "BuildingLevel")
    trap_max = read_max_levels(logic / "capital_traps.csv", "Level")
    character_max = read_max_levels(logic / "capital_characters.csv", "TroopLevel")
    spell_max = read_max_levels(logic / "capital_spells.csv", "Level") if (logic / "capital_spells.csv").is_file() else {}
    apply_object_max_levels(district.get("buildings", []), 63, building_max, names, district_cap, "building")
    apply_object_max_levels(district.get("traps", []), 67, trap_max, names, district_cap, "trap")
    if SQUAD not in character_max or UNIT not in character_max:
        raise SystemExit("В capital_characters не найдены уровни Mountain Golem Squad / Mountain Golem")
    golem_level = min(character_max[SQUAD], district_cap)
    golem_character_level = min(character_max[UNIT], district_cap)
    if golem_level != golem_character_level:
        raise SystemExit(f"Mountain Golem Squad/character levels differ: {golem_level}/{golem_character_level}")
    print("Mountain Golem level:", golem_level, "| unit_upgrades cnt:", golem_level - 1)

    reference = json.loads((engine / "examples/reference-19.32.4/attack.json").read_bytes())
    deploy, target = aim(topology, district["buildings"])
    report = {
        "slots": slots, "ids": ids, "unknown": unknown, "deploy": deploy, "target": target,
        "district": args.district, "districtMaxLevel": district_cap,
        "mountainGolemLevel": golem_level,
        "buildingLevels": sorted({int(item["lvl"]) + 1 for item in district.get("buildings", [])}),
        "trapLevels": sorted({int(item["lvl"]) + 1 for item in district.get("traps", [])}),
        "probes": {},
    }

    def probe(name, doc, ticks=(), actor_ticks=()):
        try:
            with clash_sim.ReplayPool(1, worker_command=worker) as pool:
                raw = pool.run(doc, ticks, actor_ticks=actor_ticks, actor_health=bool(actor_ticks))
            row = summarize(raw, names)
            row["commandCount"] = raw.get("commandCount")
        except Exception as error:  # падение worker тоже результат эксперимента
            row = {"error": " ".join(str(error).split())[-500:]}
        report["probes"][name] = row
        (OUT / "capital_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(short(name, row))
        return row

    probe("эталон", reference)
    ticks, actor_ticks = (10, 200, END_TICK), tuple(range(10, END_TICK + 1, 10))
    level = None
    for label, candidate in (("район как есть", district), ("район в оболочке", merged_level(reference["level"], district))):
        row = probe(label, document(reference, candidate, [], 100), ticks=(10, 100))
        if "error" not in row and row["buildings"] and 63 in row["classes"] and level is None:
            level = candidate
    if level is None:
        raise SystemExit("Уровень Столицы не загрузился ни в одном варианте")
    # Один вызов команды высадки — один Mountain Golem; cnt=2 оставляет резерв,
    # чтобы движок не завершил бой сразу после исчерпания доступных команд.
    doc = document(reference, level, [command(PLACE_ATTACKER, ids[SQUAD], *deploy)],
                    END_TICK, units=[ids[SQUAD]], unit_upgrade_levels={ids[SQUAD]: golem_level})
    probe("Mountain Golem (одна высадка)", doc, ticks, actor_ticks)
    if ids[SPELL]:
        spell_level = min(spell_max.get(SPELL, 1), district_cap)
        doc = document(reference, level, [command(CAST_SPELL, ids[SPELL], *target)], END_TICK,
                       spells=[ids[SPELL]], spell_upgrade_levels={ids[SPELL]: spell_level})
        probe("заклинание", doc, ticks)


if __name__ == "__main__":
    main()
