import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("probe", ROOT / "tools/03_capital_probe.py")
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def test_patch_source_adds_one_line():
    source = "    x;\n        " + probe.ANCHOR + "    y;\n"
    assert probe.patch_source(source).count("SLOT") == 1
    with pytest.raises(SystemExit):
        probe.patch_source("changed")


def test_slots_and_ids(tmp_path):
    assert probe.parse_slots("SLOT 62 0 logic/capital_buildings.csv\nSLOT 1 1 x\nnoise") == {
        "logic/capital_buildings.csv": 62}
    table = tmp_path / "t.csv"
    table.write_text('"Name","Level"\n"String","int"\n"A","1"\n"","2"\n"B","1"\n', encoding="utf-8")
    assert probe.read_table(table, 7) == {"A": 7000000, "B": 7000001}
    assert probe.read_max_levels(table, "Level") == {"A": 2, "B": 1}


def test_district_max_level_profile():
    assert probe.UNIT == "Mountain Golem"
    assert not hasattr(probe, "SQUAD")
    assert probe.DISTRICT_MAX_LEVEL == {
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


def test_document_and_aim():
    topology = json.loads((ROOT / "district_topologies/golem_quarry_topology.json").read_bytes())
    deploy, target = probe.aim(topology, [{"x": 14, "y": 24}])
    assert target == [14 * 512 + 256, 24 * 512 + 256]
    assert topology["map"]["cells"][deploy[1] // 512][deploy[0] // 512] == "deployment_zone"
    reference = {"attacker": {"name": "a"}, "level": {"wave_num": 1, "buildings": [1]}}
    level = probe.merged_level(reference["level"], {"buildings": [2]})
    doc = probe.document(reference, level, [], 100, units=[5], unit_upgrade_levels={5: 5})
    assert doc["level"]["buildings"] == [2] and doc["level"]["wave_num"] == 1
    assert doc["attacker"]["units"] == [{"id": 5, "cnt": 2}]
    assert doc["attacker"]["unit_upgrades"] == [{"id": 5, "cnt": 4}]


def test_summarize():
    building = {"id": 1, "dataId": 63000000, "hp": 10, "maxHp": 10}
    result = {"frames": [{"buildings": [building]}, {"buildings": [{**building, "hp": 5}]}],
              "actorFrames": [[10, [[1, 9, 0, 0], [2, 9, 0, 0]]]], "stars": 0, "destruction": 0}
    row = probe.summarize(result, {9: "Unit"})
    assert (row["buildings"], row["damaged"], row["actors"], row["classes"]) == (1, 1, {"Unit": 2}, [63])
    assert "Unit" in probe.short("x", row)
