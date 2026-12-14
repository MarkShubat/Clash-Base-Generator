import copy
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))
import coevo  # noqa: E402
import layout  # noqa: E402

BASE = layout.read_json(ROOT / "examples/golem_quarry/gq_dh5_default_valid.json")
RECIPE = layout.read_json(ROOT / "scenarios/golem_quarry/gq_oneshot_v2.json")
CONFIG = dict(seed=1, seeds=2, attack_children=4, elite=2, base_children=3, hall=2, changes=3, radius=6,
              time_jitter=20, placement_jitter=2.0, share=0.3)


def items(document):
    return layout.board_of(document)[1]


def fake_score(document, recipe, seed):
    """Детерминированная замена движка: зависит и от базы, и от атаки."""
    value = random.Random(coevo.key([items(document), recipe["orders"], seed])).randrange(101)
    return value // 34, value, 0, -(100 - value)


def test_base_mutation_keeps_inventory_walls_and_validity():
    rng, document = random.Random(3), BASE
    for _ in range(30):
        document = coevo.mutate_base(rng, document, 6, 3)
        assert layout.validate(document) == []
    assert Counter(i["key"] for i in items(document)) == Counter(i["key"] for i in items(BASE))
    walls = lambda d: sorted((i["x"], i["y"]) for i in items(d) if i["key"] == "Wall")
    assert walls(document) == walls(BASE)
    assert items(document) != items(BASE)


def test_repair_moves_only_drops_newly_blocked_by_base_mutation():
    hall = {"key": "District Hall", "x": 10, "y": 10, "level": 5}
    cells = layout.read_json(ROOT / "district_topologies/golem_quarry_topology.json")["map"]["cells"]
    x, y = next((x, y) for x in range(50) for y in range(50) if cells[y][x] == "deployment_zone")
    covering = {**hall, "x": x, "y": y}
    recipe = {"district": "GolemQuarryDistrict", "orders": [
        {"card": "Unit", "x": x, "y": y, "at": 0}, {"card": "Spell", "x": x, "y": y, "at": 0}]}
    fixed = coevo.repair(recipe, [covering], [hall], {"Spell"})
    unit, spell = fixed["orders"]
    assert (int(unit["x"] + 0.5), int(unit["y"] + 0.5)) not in layout.red_zone([covering])
    assert spell == recipe["orders"][1]
    assert recipe["orders"][0]["x"] == x  # особь не меняется
    assert coevo.repair(recipe, [covering], [covering], set()) == recipe


def test_base_score_prefers_weaker_best_attack():
    strong = [(3, 100, 0, 3, 0, 0), (0, 10, 0, 0, 0, -90)]
    even = [(2, 80, 0, 2, 0, -20), (2, 80, 0, 2, 0, -20)]
    assert coevo.base_score(even) < coevo.base_score(strong)


def test_resume_from_checkpoint_matches_continuous_run():
    def run(state, count):
        arena = coevo.Arena(fake_score, state["reference"], set(), 4)
        for _ in range(count):
            coevo.step(state, arena)
        return state

    fresh = lambda: coevo.new_state(BASE, [RECIPE], CONFIG)
    continuous = run(fresh(), 3)
    resumed = run(copy.deepcopy(run(fresh(), 1)), 2)
    assert resumed == continuous
    assert layout.validate(continuous["base"]) == []
    report = coevo.check(continuous, coevo.Arena(fake_score, BASE, set(), 2), 3)
    assert report["seeds"][0] == coevo.CHECK_SEED
