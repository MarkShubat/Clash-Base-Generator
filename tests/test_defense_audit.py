"""Regression tests for defense search and shared evaluation panels."""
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
    assert genome.finish(base, items, district, s.proposal_cfg) is not None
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
    child = p.base_genome.crossover(random.Random(3), base, donor, s.cfg)
    assert child and child != base and not p.layout.validate(child)


def test_tournament_rank_prioritizes_two_stars():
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
    assert defense.selection(breach, "all", {}, cfg) > defense.selection(safe, "all", {}, cfg)


def test_all_lines_can_rebuild_and_import_from_walls():
    lines = defense.defense_islands
    s = search()
    parents = [s.reference] * 6
    parents[3] = s.random_base(random.Random(1))
    for i in range(6):
        child, op = next(lines.propose(s, parents, random.Random(1), 1, None, [i], set()))
        assert op == "major" and not p.layout.validate(child)
        assert p.layout.count_report(child) == ({}, {})
        before, after = (p.layout.board_of(doc)[1] for doc in (parents[i], child))
        buildings = [(a, b) for a, b in zip(before, after) if a["key"] != "Wall"
                     and p.base_genome.catalog()[a["key"]]["kind"] != "trap"]
        assert sum(a != b for a, b in buildings) >= len(buildings)//3 - 1
        child, op = lines.broad_trial(s, parents, i, random.Random(3), 0)
        assert op.startswith("cross_") and (i == 3 or op == "cross_walls")
        assert not p.layout.validate(child)
        assert lines.broad_trial(s, parents, i, random.Random(3), 10)[1] == "major"


def test_neutral_steps_leave_elite_intact():
    records = [dict(base=i, score=90) for i in range(9)]
    trials = [[6], [], [], [7], [], [8]]
    keep = defense.defense_islands.survivors(records, trials, records[0], set(),
                                            random.Random(1), lambda r: r["score"], {})
    assert keep == [0, 1, 2, 7, 4, 8]


def test_atomic_gate_and_rollback():
    genome = p.base_genome
    district = p.layout.board_of(search().reference)[0]
    items = [dict(key="Wall", x=x, y=10) for x in (10, 13, 20, 21, 22, 23)]
    grid = genome.Grid(district, items)
    grid.cells = [["grass"]*50 for _ in range(50)]
    assert defense_geometry.move_gate(grid, list(range(6)), random.Random(0), 2)
    assert set(grid.taken) == {(x, 10) for x in (10, 11, 12, 13, 20, 23)}
    old = grid.taken.copy()
    assert not genome.transplant(grid, {0: (20, 10), 1: (-1, 10)})
    assert grid.taken == old


def test_reordered_donor_and_incompatible_level():
    s = search()
    genome = p.base_genome
    items = [dict(i) for i in reversed(p.layout.board_of(s.reference)[1])]
    log = next(o for o in items if o["key"] == "Log Trap")
    log["mode"] = "sw" if log.get("mode") != "sw" else "nw"
    donor = genome.coevo.replace_items(s.reference, items)
    child = genome.crossover(random.Random(1), s.reference, donor, s.cfg)
    assert log in p.layout.board_of(child)[1] and child != s.reference
    log["level"] -= 1
    assert not genome.crossover(random.Random(1), s.reference, donor, s.cfg)


def test_wave_two_uses_common_opening_and_requires_success():
    s = search()
    initial = {(0, 0)}
    s.cells = lambda base: initial
    s.after_cells = lambda base, dead: initial | {(i+1, 0) for i in dead}
    s.arena.training_histories = lambda *args: [(None, {0: mask}) for mask in (3, 1, 3)]
    pair = [dict(orders=[]), dict(orders=[dict(card="Super Giant", x=2, y=0, at=80)])]
    def batch(base, pairs, seeds):
        rows = []
        for candidate in pairs:
            prepared = defense.prepare(candidate, initial, s.limits["spells"])
            x = prepared[1]["orders"][0]["x"]
            assert x in (1, 2)
            bad = x == 2
            rows.append(((-int(bad), 75, 0, 0, 1, 0), [[], [0] if bad else []], 0, prepared))
        return rows
    result = defense.training_record(s, s.reference, {"hall": [pair]}, batch, defense.TRAIN, False)
    assert result["pair"][1]["orders"][0]["x"] == 1
    stats = result["profile"]["hall"]
    assert stats["total"] == stats["repaired"] == 1 and not stats["rejected"]
    s.after_cells = lambda *args: initial | {(2, 0)}
    result = defense.training_record(s, s.reference, {"hall": [pair]}, batch, defense.TRAIN, False)
    assert result["profile"]["hall"]["rejected"] == 1


def test_human_audit_has_common_new_recipes(tmp_path):
    s = search()
    state = s.start(42)
    s.humans = {"test": s.reference}
    p.storage.save_json(tmp_path/"state.json", state)
    defense.audit(s, tmp_path, ["current", "human"], 2, 801000, 2, fresh=True)
    a, b = [p.layout.read_json(path) for path in (tmp_path/"audit").glob("*.json")]
    assert a["groups"] == b["groups"] and len(a["groups"]) == 5
    assert a["fresh_recipes"] and b["geometry"]["start_cells"] > 0


def test_meta_can_follow_focus_without_replacing_elite():
    records = [dict(base=i, overall=80+i, focus=90-i) for i in range(3)]
    keep = defense.defense_islands.survivors(
        records, [[], [2]], records[0], set(), random.Random(0),
        lambda r: r["overall"], {}, focus_rank=lambda r: r["focus"])
    assert keep == [0, 2]


def test_new_defaults_and_saved_opt_out():
    state = {}
    defense.configure(state, {})
    assert state["defense"]["islands"]
    defense.configure(state, {"islands": False})
    defense.configure(state, {})
    assert not state["defense"]["islands"]


def test_profile_identifies_distinct_threats():
    rows = [((0, 80, 0, 0, 2, 1), [], 1/3, ["a"]),
            ((0, 92, 0, 0, 1, 0), [], 0, ["b"])]
    profile = defense.profile({"ground": [1, 2]}, rows)["ground"]
    assert profile["damage_pair"] != profile["clear_pair"] == profile["two_pair"]


def test_size_swap_repacks_obstacles():
    s = search()
    district, source, _ = p.layout.board_of(s.reference)
    grid = p.base_genome.Grid(district, source)
    small, large = [next(dict(obj) for i, obj in enumerate(source) if grid.size(i) == size)
                    for size in [(2, 2), (3, 3)]]
    items = [dict(small, x=10, y=10), dict(large, x=20, y=20), dict(key="Wall", x=12, y=10)]
    grid = p.base_genome.Grid(district, items)
    grid.cells = [["grass"]*50 for _ in range(50)]
    assert p.base_genome.transplant(grid, {0: (20, 20), 1: (10, 10)})
    assert grid.taken[12, 10] == 1 and len(grid.taken) == 14
    assert grid.taken[items[2]["x"], items[2]["y"]] == 2


def test_specialist_refresh_requires_stall_and_gap():
    lines = defense.defense_islands
    records = [dict(base=i, profile={"hall": dict(damage=80 if not i else 89, two=0, rejected=0)})
               for i in range(6)]
    state = dict(line_stalls=[5]*6, line_progress=[1]*6)
    keep = list(range(6))
    trials = [[None] for _ in keep]
    state["line_stalls"][5] = 4
    assert lines.migrate(state, records, trials, keep, records[0], False) == ["walls"]
    assert keep == [0, 1, 2, 0, 4, 5]
    assert state["line_stalls"][3] == state["line_progress"][3] == 0
    state["line_stalls"][5] = 5
    records[5]["profile"]["hall"]["damage"] = 87
    assert not lines.migrate(state, records, trials, keep, records[0], False)
    records[5]["profile"]["hall"]["two"] = 1/3
    assert lines.migrate(state, records, trials, keep, records[0], True) == ["local"]


def test_parallel_panel_matches_serial_and_tracks_incumbent():
    from test_pair_defense import setup
    import copy
    s, state = setup(96, islands=True)
    first, rows = s.step(copy.deepcopy(state), 1)
    one = s.stats
    second, parallel = s.step(state, 8)
    assert first == second and rows == parallel
    assert "winner_op=incumbent" in one and "line_wins=" in one
    assert "winner_op=incumbent" in s.stats


def test_fresh_checks_and_behavior_metrics():
    import json
    s = search()
    state = dict(s.start(22), adaptive=1)
    def evaluate(base, pair, seeds):
        return (0, 93, 0, 0), [[], []], 0 if len(seeds) == 3 else 1
    s.arena.evaluate = evaluate
    first, _ = s.step(state, 1)
    assert "verify_seed=10000003" in s.stats and first["checked_pairs"]
    after, _ = s.step(json.loads(json.dumps(first)), 2)
    assert "verify_seed=10000006" in s.stats and "island_behavior=elite:" in s.stats
    assert "verify_skipped=0 " not in s.stats and "verify_skipped=" in s.stats
    assert set(first["checked_pairs"]) <= set(after["checked_pairs"])
    assert any(":cross:" in op for sources in s.attack_sources.values() for op in sources)


def test_independent_audit_sample_size(tmp_path):
    from pair_audit import audit
    s = search()
    path = tmp_path / "champions" / "000014.json"
    p.storage.save_json(path, dict(base=s.reference, pair=s.baseline, verify_seed=1293))
    audit(s.arena, tmp_path, [14], 2, 710000, "test", samples=40)
    report = p.layout.read_json(next((tmp_path/"audit").glob("*-40.json")))
    assert report["summary"]["samples"] == len(report["rows"]) == 40
    assert [r["seed"] for r in report["rows"]] == list(range(710000, 710040))
