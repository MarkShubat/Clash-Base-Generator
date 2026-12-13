import copy
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import layout  # noqa: E402

SPEC = importlib.util.spec_from_file_location("run_layout", ROOT / "sim/run_layout.py")
run_layout = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(run_layout)

VALID = layout.read_json(ROOT / "examples/golem_quarry/valid.board.json")


def broken(**changes):
    document = copy.deepcopy(VALID)
    document["board"]["items"][0].update(changes)
    return layout.validate(document)


def test_valid_board_roundtrip():
    assert layout.validate(VALID) == []
    assert layout.engine_board(VALID) == VALID


def test_author_dh5_plan_is_rejected_for_terrain_only():
    problems = layout.validate(layout.read_json(ROOT / "examples/golem_quarry/invalid_dh5.author-plan.json"))
    assert len(problems) == 4
    assert all("стоит на mountain" in text for text in problems)


def test_rejects_broken_items():
    second = VALID["board"]["items"][1]
    assert any("неизвестный" in p for p in broken(key="Nope"))
    assert any("вне поля" in p for p in broken(x=50))
    assert any("уровень" in p for p in broken(level=6))
    assert any("пересекается" in p for p in broken(x=second["x"], y=second["y"]))
    assert any("mode" in p for p in broken(mode="air-ish"))


def test_requires_one_hall_and_real_obstacles():
    document = copy.deepcopy(VALID)
    document["board"]["items"] = [i for i in document["board"]["items"] if i["key"] != "District Hall"]
    assert any("ратуш: 0" in p for p in layout.validate(document))
    document = copy.deepcopy(VALID)
    document["board"]["obstacles"] = []
    assert any("obstacles" in p for p in layout.validate(document))


def test_every_district_has_obstacles_entry():
    for district_id in layout.DISTRICTS:
        assert isinstance(layout.district_obstacles(district_id), list)


def test_attack_request():
    request = run_layout.request_for(VALID, "capital:Super Barbarian", 5, 3, 180)
    assert (request["from"], request["until"]) == (3119, 3599)
    assert [o["at"] for o in request["orders"]] == [0, 1, 2]
    x, y = request["orders"][0]["x"], request["orders"][0]["y"]
    cells = layout.read_json(ROOT / "district_topologies/golem_quarry_topology.json")["map"]["cells"]
    assert cells[y][x] == "deployment_zone"
    assert run_layout.request_for(VALID, "c", 1, 0, 2)["orders"] == []
