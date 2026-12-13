import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("capital_layout", ROOT / "tools/04_render_capital_layout.py")
layout = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(layout)


def test_table_records_preserves_max_level_continuation_rows(tmp_path):
    path = tmp_path / "capital_buildings.csv"
    path.write_text(
        "Name,BuildingLevel,Width,Height\n"
        "String,int,int,int\n"
        "Capital Hall,1,6,6\n"
        ",2,,\n"
        ",3,,\n"
        ",4,,\n"
        ",5,,\n"
        ",6,,\n"
        ",7,,\n"
        ",8,,\n"
        ",9,,\n"
        ",10,,\n"
        "Wall,1,1,1\n"
        ",2,,\n"
        ",3,,\n"
        ",4,,\n"
        ",5,,\n",
        encoding="utf-8",
    )
    rows = layout.table_records(path, "BuildingLevel")
    assert [row["Name"] for row in rows] == ["Capital Hall", "Wall"]
    assert [int(row["_max_level"]) for row in rows] == [10, 5]
    assert layout.footprint(rows, 63000000, 63) == (6, 6, "Capital Hall")
    assert layout.footprint(rows, 63000001, 63) == (1, 1, "Wall")


def test_apply_max_levels_respects_district_cap_and_object_cap():
    source = {
        "buildings": [{"data": 63000000, "lvl": 0}, {"data": 63000001, "lvl": 0}],
        "traps": [{"data": 67000000, "lvl": 0}],
    }
    buildings = [
        {"Name": "Capital Hall", "Width": "6", "Height": "6", "_max_level": "10"},
        {"Name": "Wall", "Width": "1", "Height": "1", "_max_level": "5"},
    ]
    traps = [{"Name": "Mine", "Width": "1", "Height": "1", "_max_level": "5"}]
    level5 = layout.apply_max_levels(source, buildings, traps, 5)
    level4 = layout.apply_max_levels(source, buildings, traps, 4)
    assert [x["lvl"] + 1 for x in level5["buildings"]] == [5, 5]
    assert [x["lvl"] + 1 for x in level5["traps"]] == [5]
    assert [x["lvl"] + 1 for x in level4["buildings"]] == [4, 4]
    assert [x["lvl"] + 1 for x in level4["traps"]] == [4]
    assert source["buildings"][0]["lvl"] == 0  # source JSON is not mutated


def test_render_marks_deployment_and_max_levels(tmp_path):
    topology = {
        "district": "test",
        "map": {
            "width": 3,
            "height": 3,
            "cells": [
                ["grass", "deployment_zone", "grass"],
                ["grass", "grass", "grass"],
                ["grass", "grass", "grass"],
            ],
        },
    }
    level = {
        "buildings": [{"data": 63000000, "lvl": 4, "x": 0, "y": 0}],
        "traps": [{"data": 67000000, "lvl": 4, "x": 2, "y": 2}],
    }
    building_rows = [{"Name": "Capital Hall", "Width": "2", "Height": "2", "_max_level": "10"}]
    trap_rows = [{"Name": "Mine", "Width": "1", "Height": "1", "_max_level": "5"}]
    asset_root = tmp_path / "assets/capital"
    (asset_root / "buildings").mkdir(parents=True)
    (asset_root / "traps").mkdir(parents=True)
    (asset_root / "buildings/_placeholder.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><rect width="8" height="8"/></svg>',
        encoding="utf-8",
    )
    (asset_root / "traps/_placeholder.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><circle cx="4" cy="4" r="3"/></svg>',
        encoding="utf-8",
    )
    svg, deploy = layout.render(topology, level, building_rows, trap_rows, 5, asset_root, tmp_path)
    assert deploy == (1, 0)
    assert "Capital Hall L5" in svg and "Mine L5" in svg
    assert "Selected valid deployment cell (1,0)" in svg
    assert 'href="data:image/svg+xml;base64,' in svg
    assert "../assets/capital/" not in svg
