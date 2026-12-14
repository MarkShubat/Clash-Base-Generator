#!/usr/bin/env python3
"""Лимиты объектов по районам из пакета clash-of-clans-data (MIT, chiefpansancolt).

Пишет data/processed/inventory.json: {район: {объект: [лимит на уровне ратуши 1, 2, ...]}}.
"""
import io
import json
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.19.1"
URL = f"https://registry.npmjs.org/clash-of-clans-data/-/clash-of-clans-data-{VERSION}.tgz"
DISTRICTS = {"barbarianCamp": "barbarian_camp", "wizardValley": "wizard_valley",
             "balloonLagoon": "balloon_lagoon", "buildersWorkshop": "builders_workshop",
             "dragonCliffs": "dragon_cliffs", "golemQuarry": "golem_quarry",
             "skeletonPark": "skeleton_park", "goblinMines": "goblin_mines"}
# имя в пакете -> имя в таблицах игры (каталог редактора)
NAMES = {"Flying Fortress Yard": "Flying Fortress Barracks", "Goblin Outpost": "Goblin Post",
         "Hidden Mega Tesla": "Mega Tesla", "Hog Raider Barracks": "Hog Rider Barracks",
         "Mega Sparky Workshop": "Mega Sparky Barracks", "Mountain Golem Quarry": "Mountain Golem Barracks",
         "Power P.E.K.K.A Barracks": "Super PEKKA Barracks", "Raid Cart Post": "Siege Cart Post"}
SKIP = ("troops", "spells", "forge", "leagues")


def main():
    with urllib.request.urlopen(URL, timeout=60) as response:
        archive = tarfile.open(fileobj=io.BytesIO(response.read()), mode="r:gz")
    catalog = json.loads((ROOT / "web/layout-editor/data/object_catalog.json").read_bytes())
    known = {item["name"] for item in catalog["buildings"] + catalog["traps"]}
    result = {"capital_peak": {"Capital Hall": [1] * 10}}
    for slug in DISTRICTS.values():
        result[slug] = {"District Hall": [1] * (4 if slug in ("skeleton_park", "goblin_mines") else 5)}
    for member in archive.getmembers():
        parts = member.name.split("/")
        if parts[:3] != ["package", "data", "clan-capital"] or not member.name.endswith(".json") or parts[3] in SKIP:
            continue
        data = json.load(archive.extractfile(member))
        for entry in data if isinstance(data, list) else [data]:
            if entry["name"] in ("District Hall", "Capital Hall"):
                continue
            name = NAMES.get(entry["name"], entry["name"])
            if name not in known:
                raise SystemExit(f"нет в каталоге редактора: {name}")
            peak = entry.get("availablePerCapitalHall")
            if peak:
                result["capital_peak"][name] = [row["count"] for row in peak]
            for row in entry.get("availablePerDistrict", []):
                result[DISTRICTS[row["district"]]][name] = row["countPerDistrictHall"]
    districts = []
    for slug, items in sorted(result.items()):
        rows = ",\n".join(f"   {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(items.items()))
        districts.append(f'  "{slug}": {{\n{rows}\n  }}')
    out = ROOT / "data/processed/inventory.json"
    out.write_text(f'{{\n "source": "clash-of-clans-data@{VERSION}",\n "districts": {{\n'
                   + ",\n".join(districts) + "\n }\n}\n", encoding="utf-8")
    print(f"{out.relative_to(ROOT)}: " + ", ".join(
        f"{slug} {sum(v[-1] for v in items.values())}" for slug, items in sorted(result.items())))


if __name__ == "__main__":
    main()
