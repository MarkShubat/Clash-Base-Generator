import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))
import army  # noqa: E402
import army_genome  # noqa: E402
import base_genome  # noqa: E402
import drops  # noqa: E402
import layout  # noqa: E402

BASELINE = ROOT / "scenarios/golem_quarry/baseline"
BASE = layout.read_json(BASELINE / "base.json")
RECIPE = layout.read_json(BASELINE / "scenario.json")
CONFIG, LIMITS = base_genome.load(), army.load()
DISTRICT, ITEMS, _ = layout.board_of(BASE)
ZONE = base_genome.approx_zone(DISTRICT, ITEMS)


def keys(document):
    return Counter((i["key"], i.get("level")) for i in layout.board_of(document)[1])


def test_random_base_is_valid_full_and_leaves_deploy_space():
    bases = [base_genome.random_base(random.Random(seed), BASE, CONFIG) for seed in range(5)]
    assert all(bases)
    for base in bases:
        assert layout.validate(base) == [] and layout.count_report(base) == ({}, {})
        assert keys(base) == keys(BASE)
        assert base_genome.deploy_cells(DISTRICT, layout.board_of(base)[1]) >= CONFIG["min_deploy_cells"]
    assert len({str(layout.board_of(b)[1]) for b in bases}) == 5
    assert base_genome.random_base(random.Random(0), BASE, CONFIG) == base_genome.random_base(random.Random(0), BASE, CONFIG)


def test_base_mutation_moves_walls_and_keeps_everything_valid():
    rng, base, moved_walls = random.Random(3), BASE, False
    for _ in range(60):
        child = base_genome.mutate(rng, base, 6, 3, CONFIG)
        assert child and layout.validate(child) == [] and keys(child) == keys(BASE)
        old, new = layout.board_of(base)[1], layout.board_of(child)[1]
        moved_walls |= any(a["key"] == "Wall" and (a["x"], a["y"]) != (b["x"], b["y"]) for a, b in zip(old, new))
        assert base_genome.deploy_cells(DISTRICT, new) >= CONFIG["min_deploy_cells"]
        base = child
    assert moved_walls


def test_trap_modes_stay_legal_after_mutation():
    rng, base = random.Random(5), BASE
    for _ in range(60):
        base = base_genome.mutate(rng, base, 6, 3, CONFIG) or base
    assert all(i.get("mode") in layout.MODES[i["key"]] for i in layout.board_of(base)[1] if i["key"] in layout.MODES)


def test_wall_segment_moves_together():
    items = [dict(item) for item in ITEMS]
    grid = base_genome.Grid(DISTRICT, items)
    walls = [i for i, item in enumerate(items) if item["key"] == "Wall"]
    i = next(i for i in walls if len(base_genome.wall_run(grid, i)[0]) > 2)
    run, axis = base_genome.wall_run(grid, i)
    before = [(items[j]["x"], items[j]["y"]) for j in run]
    for across in (1, -1, 2, -2):
        if base_genome.shift(grid, run, axis[1] * across, axis[0] * across):
            assert [(items[j]["x"], items[j]["y"]) for j in run] == [(x + axis[1] * across, y + axis[0] * across)
                                                                      for x, y in before]
            return
    raise AssertionError("отрезок не сдвинулся ни в одну сторону")


def test_random_army_fits_limits_and_is_sorted():
    settings = CONFIG["random_attack"]
    for seed in range(20):
        recipe = army_genome.random_recipe(random.Random(seed), DISTRICT, ITEMS, "r", LIMITS, settings, ZONE)
        assert army.problems(recipe, LIMITS) == []
        assert [o["at"] for o in recipe["orders"]] == sorted(o["at"] for o in recipe["orders"])
        troops, spells = army.spaces(recipe, LIMITS)
        assert troops >= LIMITS["troop_spaces"] - 5 and spells >= LIMITS["spell_spaces"] - 2
        assert all(drops.inside(o, ZONE) for o in recipe["orders"] if o["card"] in LIMITS["units"])


def test_army_mutation_keeps_limits_and_changes_composition():
    rng, recipe, seen = random.Random(1), RECIPE, set()
    for _ in range(200):
        recipe = army_genome.mutate(rng, recipe, LIMITS, CONFIG["army_mutation"], 20, 2.0, 0.15)
        assert army.problems(recipe, LIMITS) == []
        assert [o["at"] for o in recipe["orders"]] == sorted(o["at"] for o in recipe["orders"])
        seen.add(tuple(sorted(army.counts(recipe).items())))
    assert len(seen) > 20


def test_mutated_attacks_stay_in_zone_without_rejections_by_construction():
    rng = random.Random(7)
    recipe = army_genome.random_recipe(rng, DISTRICT, ITEMS, "r", LIMITS, CONFIG["random_attack"], ZONE)
    for _ in range(300):
        recipe = army_genome.mutate(rng, recipe, LIMITS, CONFIG["army_mutation"], 20, 3.0, 0.5, zone=ZONE)
        assert all(drops.inside(o, ZONE) for o in recipe["orders"] if o["card"] in LIMITS["units"])


def test_rejected_drops_are_repaired_into_zone():
    rng = random.Random(2)
    recipe = army_genome.random_recipe(rng, DISTRICT, ITEMS, "r", LIMITS, CONFIG["random_attack"], ZONE)
    bad = [i for i, o in enumerate(recipe["orders"]) if o["card"] in LIMITS["units"]][:2]
    for i in bad:
        recipe["orders"][i] = {**recipe["orders"][i], "x": 0.0, "y": 0.0}
    assert not any(drops.inside(recipe["orders"][i], ZONE) for i in bad)
    config = {**CONFIG["army_mutation"], "repair": 1.0}
    fixed = army_genome.mutate(rng, recipe, LIMITS, config, 20, 2.0, 0.15, zone=ZONE, rejected=bad)
    assert all(drops.inside(fixed["orders"][i], ZONE) for i in bad)
    assert [o["at"] for o in fixed["orders"]] == [o["at"] for o in recipe["orders"]]
