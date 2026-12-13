import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("capital_layout", ROOT / "tools/04_render_capital_layout.py")
layout = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(layout)


def test_table_records_skips_only_types_row(tmp_path):
    path = tmp_path / "capital_buildings.csv"
    path.write_text("Name,Width,Height\nString,int,int\nCapital Hall,6,6\nWall,1,1\n", encoding="utf-8")
    rows = layout.table_records(path)
    assert [row["Name"] for row in rows] == ["Capital Hall", "Wall"]
    assert layout.footprint(rows, 63000000, 63) == (6, 6, "Capital Hall")
    assert layout.footprint(rows, 63000001, 63) == (1, 1, "Wall")


def test_render_marks_deployment_and_object_footprints():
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
        "buildings": [{"data": 63000000, "x": 0, "y": 0}],
        "traps": [{"data": 67000000, "x": 2, "y": 2}],
    }
    building_rows = [{"Name": "Capital Hall", "Width": "2", "Height": "2"}]
    trap_rows = [{"Name": "Mine", "Width": "1", "Height": "1"}]
    svg, deploy = layout.render(topology, level, building_rows, trap_rows)
    assert deploy == (1, 0)
    assert "Capital Hall" in svg and "Mine" in svg
    assert "Selected valid deployment cell (1,0)" in svg
