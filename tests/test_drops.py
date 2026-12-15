import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
import drops  # noqa: E402
import storage  # noqa: E402

ZONE = {(x, y) for x in range(10, 14) for y in range(10, 14)}
SPELLS = {"Heal"}


def order(card, x, y, **extra):
    return {"card": card, "x": x, "y": y, "at": 0, **extra}


def test_snap_moves_units_but_not_spells_or_late_drops():
    recipe = {"orders": [order("Battle Ram", 3, 11), order("Heal", 3, 11), order("Super Giant", 3, 11, late=True),
                         order("Super Barbarian", 11.4, 10.6)]}
    snapped = drops.snap(recipe, ZONE, SPELLS)["orders"]
    assert (snapped[0]["x"], snapped[0]["y"]) == (10, 11) and "late" not in snapped[0]
    assert snapped[1] == recipe["orders"][1] and snapped[2] == recipe["orders"][2]
    assert snapped[3] == recipe["orders"][3]  # уже внутри зоны, дробные координаты сохраняются


def test_mark_late_protects_existing_outside_drops():
    recipe = {"orders": [order("Battle Ram", 3, 11), order("Super Giant", 11, 11)]}
    marked = drops.mark_late(recipe, ZONE, SPELLS)
    assert marked["orders"][0]["late"] and "late" not in marked["orders"][1]
    assert drops.snap(marked, ZONE, SPELLS) == marked


def test_repair_only_touches_rejected_units():
    recipe = {"orders": [order("Battle Ram", 3, 11), order("Super Giant", 30, 30), order("Heal", 30, 30)]}
    fixed = drops.repair_rejected(recipe, [1, 2], ZONE, SPELLS)["orders"]
    assert fixed[0] == recipe["orders"][0] and fixed[2] == recipe["orders"][2]
    assert (fixed[1]["x"], fixed[1]["y"]) == (13, 13)


def test_storage_keeps_only_a_few_states_and_best_entries(tmp_path):
    for generation in range(1, 8):
        storage.save_generation(tmp_path, generation, {"generation": generation}, keep=3)
    names = sorted(p.name for p in tmp_path.glob("state*.json"))
    assert names == ["state.000006.json", "state.000007.json", "state.json"]
    assert json.loads((tmp_path / "state.json").read_text()) == {"generation": 7}
    storage.keep_best(tmp_path / "elite", [(5, "e"), (1, "a"), (3, "c"), (2, "b")], 2)
    assert sorted(p.name for p in (tmp_path / "elite").glob("*.json")) == ["elite_1.json", "elite_2.json"]
    storage.keep_best(tmp_path / "elite", [(9, "z")], 2)
    assert [p.name for p in (tmp_path / "elite").glob("*.json")] == ["elite_1.json"]
    cache = {i: i for i in range(10)}
    storage.trim(cache, 4)
    assert list(cache) == [6, 7, 8, 9] and storage.folder_mb(tmp_path) < 1
