import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))
import fix_drops  # noqa: E402
import zone  # noqa: E402

CELLS = [["grass"] * 50 for _ in range(50)]


def recipe(*orders):
    return {"name": "t", "district": "d", "orders": [{"card": "U", "x": x, "y": y, "at": at} for x, y, at in orders]}


def fake_battle(variant, seed):
    """Отклоняет высадки левее x=12 (на нечётном seed - левее 13), пока не прошло 100 тиков."""
    edge = 12 + seed % 2
    ats = [o["at"] for o in variant["orders"]]
    assert ats == sorted(ats)  # в движок всегда по порядку
    rejected = tuple(i for i, o in enumerate(variant["orders"]) if o["x"] < edge and o["at"] < 100)
    return 1, 50, rejected, 10, {i: frozenset() for i in range(len(ats))}


def test_fix_clears_rejections_on_every_seed_without_moving_earlier():
    start = recipe((20, 20, 0), (10, 10, 4), (11.5, 30, 8))
    panel = fix_drops.Panel(fake_battle, 4)
    fixed, failed = fix_drops.fix(start, panel, [0, 1], CELLS, report=lambda line: None)
    assert failed is None
    assert all(not r[2] for r in panel.run([fixed], [0, 1])[0])
    assert fixed["orders"][0] == start["orders"][0]
    assert all(new["at"] >= old["at"] for new, old in zip(fixed["orders"], start["orders"]))


def test_fix_reports_drop_that_cannot_be_repaired():
    panel = fix_drops.Panel(lambda variant, seed: (0, 0, (0,), 1, {}), 2)
    fixed, failed = fix_drops.fix(recipe((5, 5, 3599)), panel, [0], CELLS, report=lambda line: None)
    assert failed == 0


def test_rejections_are_mapped_back_after_time_reorder():
    panel = fix_drops.Panel(fake_battle, 1)
    results = panel.run([recipe((5, 5, 50), (30, 30, 10))], [0])[0]
    assert results[0][2] == (0,)


def test_delaying_a_drop_that_is_still_rejected_does_not_count_as_fixed():
    def battle(variant, seed):  # правее x=12 принимается в любое время, левее - никогда
        rejected = tuple(i for i, o in enumerate(variant["orders"]) if o["x"] < 12)
        return 1, 50, rejected, 10, {}

    steps = []
    fixed, failed = fix_drops.fix(recipe((10, 30, 0)), fix_drops.Panel(battle, 2), [0, 1], CELLS, report=steps.append)
    assert failed is None
    assert fixed["orders"][0]["x"] >= 12
    assert len(steps) == 2  # одна замена, а не цепочка задержек


def test_zone_is_closed_by_walls_until_one_is_destroyed():
    wall = {"w": 1, "h": 1, "group": "wall"}
    catalogue = {"modes": {"capital": {"Wall": wall}}, "terrainArt": {},
                 "deployAreas": {"d": [0, 0, 2, 50]}, "deployMargin": 4}
    ring = [(i, j) for i in range(20, 25) for j in range(20, 25) if i in (20, 24) or j in (20, 24)]
    board = {"id": "d", "obstacles": [], "items": [{"key": "Wall", "x": x, "y": y} for x, y in ring]}
    assert (22, 22) not in zone.reachable(catalogue, board)
    assert (30, 30) in zone.reachable(catalogue, board)
    assert (22, 22) in zone.reachable(catalogue, board, frozenset({ring.index((20, 22))}))


def test_unfixable_drop_reports_whether_time_matters():
    def battle(variant, seed):  # вторая высадка принимается только до тика 1000, где угодно
        rejected = tuple(i for i, o in enumerate(variant["orders"]) if i and o["at"] >= 1000)
        order = variant["orders"]
        return 0, 0, rejected, 1, {i: frozenset() for i in range(len(order))}

    lines = []
    _, failed = fix_drops.fix(recipe((5, 5, 0), (30, 30, 1100)), fix_drops.Panel(battle, 2), [0], CELLS,
                              report=lines.append)
    assert failed == 1
    assert any(line.startswith("    t1100: принято 0 из") for line in lines)
    assert any(line.startswith("    t900: принято 1 из") for line in lines)
