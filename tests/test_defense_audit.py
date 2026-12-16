"""Reproduce search limitations without freezing them as desired behavior."""
import random

from test_adaptive_pairs import search, p
import defense_geometry
import pair_defense as defense


def test_quarry_front_filter():
    s = search()
    genome = p.base_genome
    base = s.reference
    district, items, _ = p.layout.board_of(base)
    for item in items:
        del item["x"], item["y"]
    grid = genome.Grid(district, items)
    cannons = [i for i, o in enumerate(items) if o["key"] == "Cannon"]
    front = [(41, 20), (41, 10), (41, 32), (43, 1), (45, 40), (41, 22)]
    for i, xy in zip(cannons, front):
        assert grid.fits(i, *xy)
        grid.put(i, *xy)
    rng = random.Random(0)
    for i in sorted(range(len(items)), key=lambda i: -len(grid.footprint(i, 0, 0))):
        if "x" not in items[i]:
            assert genome.scatter(rng, grid, i)
    assert not p.layout.validate(base)
    assert p.layout.count_report(base) == ({}, {})
    assert genome.deploy_cells(district, items) <= 94
    assert sum(row.count("deployment_zone") for row in grid.cells) == 258
    # Current filter rejects this legal layout. Remove this assertion when changing finish.
    assert genome.finish(base, items, district, s.cfg) is None


def test_join_after_split():
    s = search()
    child = defense_geometry.mutate(s, s.reference, random.Random(0), "split")
    assert child and defense_geometry.mutate(s, child, random.Random(0), "join")


def test_crossover_mode_only():
    s = search()
    base = s.reference
    district, items, _ = p.layout.board_of(base)
    donor = p.base_genome.coevo.replace_items(base, [
        dict(o, mode="air" if o.get("mode") != "air" else "ground") if o["key"] == "Mine" else o
        for o in items])
    assert donor != base and not p.layout.validate(donor)
    assert p.base_genome.crossover(random.Random(3), base, donor, s.cfg) is None


def test_tournament_rank_can_prefer_failed_target():
    cfg = dict(defense.DEFAULTS, objective="tournament")
    def record(stars, two):
        stats = dict(stars=stars, two=two, rejected=0, clear=0, damage=60)
        return dict(profile={"ground": stats}, score=(0, 60, 0, 0))
    breach, safe = record(2/3, 1/3), record(1, 0)
    assert not defense.passed(breach["profile"]["ground"], cfg)
    assert defense.passed(safe["profile"]["ground"], cfg)
    # With another unheld group, both candidates still miss the global threshold.
    for row in (breach, safe):
        row["profile"]["other"] = dict(breach["profile"]["ground"], damage=50)
    assert defense.selection(breach, "all", {}, cfg) < defense.selection(safe, "all", {}, cfg)
