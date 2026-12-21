import json
from pathlib import Path
import random
import tempfile

import pytest
from test_adaptive_pairs import mock_battle, search, p
import pair_defense as d


def fixed(percent, stars):
    def battle(base, recipe, seed, state=None):
        result = mock_battle(base, recipe, seed, state)
        if state:
            result.update(percent=percent, stars=stars, formula=(stars, percent))
        return result
    return battle


def setup(percent=87, stars=2, **opts):
    s = search(fixed(percent, stars))
    state = s.start(42)
    state.update(phase="DEFENSE", adaptive=1, verify_seed=122, champions=[state["hall"][0]])
    d.configure(state, opts)
    return s, state


def test_priorities_and_memory():
    cfg = dict(d.DEFAULTS)
    a = dict(damage=78, clear=0, stars=2, two=1, rejected=0)
    b = dict(a, damage=95, stars=1, two=0)
    stats = dict(golem=a, dragons=b)
    assert d.choose(cfg, stats, 0) == "dragons"
    assert d.choose(dict(cfg, objective="tournament"), stats, 0) == "golem"
    ref = d.remember(stats, {}, cfg)
    for damage in (81, 82):
        stats["golem"] = dict(a, damage=damage)
        assert d.regressions(stats, ref, 3) == damage-81
        ref = d.remember(stats, ref, cfg)
        assert ref["golem"]["damage"] == 78
    assert not d.passed(dict(a, clear=2/3), cfg)
    assert not d.passed(dict(a, rejected=1), cfg)


def test_clear_holdout_and_champion():
    s, state = setup(mode="manual", focus="champion:1", islands=True)
    after, results = s.step(state, 4)
    assert after["phase"] == "ATTACK" and s.event == "held"
    best = results[0][1]
    assert best["focus"] == "champion:1" and best["validation_start"] not in d.TRAIN
    assert set(best["validation"]) == set(best["profile"]) == set(d.pair_meta.NAMES) | {
        "champion:1", "hall", "baseline"}
    assert after["protection"]["golem"]["damage"] == 87
    assert "hall" not in after["protection"]
    assert all(not p.layout.validate(base) for base in after["bases"])


def test_sequential_resume_stall():
    s, state = setup(88, mode="sequential", sequence=["dragons", "sparky"], patience=2)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        p.storage.save_json(path/"state.json", state)
        p.run(s, path, 1, True, 42, 2)
        one = json.loads((path/"state.json").read_text())
        assert one["phase"] == "DEFENSE" and one["defense_stage"]["focus"] == "dragons"
        p.run(search(fixed(88, 2)), path, 1, True, 42, 2)
        two = json.loads((path/"state.json").read_text())
        assert two["phase"] == "ATTACK" and two["sequence_index"] == 1
        assert (path/"defense/last_stalled.json").exists()
        assert (path/"defense/best_universal.json").exists()
        assert d.choose(two["defense"], {}, 1) == "sparky"


def test_tournament_both_sides():
    s, state = setup(65, objective="tournament")
    state["phase"] = "ATTACK"
    defense, _ = s.step(state, 3)
    assert s.event == "confirmed" and defense["phase"] == "DEFENSE"
    assert s.step(defense, 3)[0]["phase"] == "DEFENSE"
    new = search(fixed(95, 1))
    assert new.step(defense, 2)[0]["phase"] == "ATTACK"
    assert new.event == "held"
    assert new.step(state, 2)[0]["phase"] == "ATTACK"
    assert p.pair_islands.rank(((0, 65, 1, 0, 2, 1), [], 0, [])) > p.pair_islands.rank(
        ((0, 95, 1, 0, 1, 0), [], 0, []))


def test_validation_can_veto():
    s, state = setup()
    def battle(base, recipe, seed, state=None):
        return fixed(91 if seed >= 60_000_000 else 80, 2)(base, recipe, seed, state)
    s.arena._battle = battle
    after, results = s.step(state, 3)
    assert after["phase"] == "DEFENSE"
    assert results[0][1]["validation"]["golem"]["damage"] == 91


def test_reject_bad_settings():
    for opts in (dict(target=100), dict(patience=0), dict(focus="champion:2"), dict(tolerance=-1)):
        with pytest.raises(ValueError):
            d.configure({}, opts)


def test_cross_preserves_parents():
    s, state = setup()
    a, b = state["bases"][:2]
    saved = json.dumps([a,b])
    rng = random.Random(2)
    children = [p.base_genome.crossover(rng, a, b, s.cfg) for _ in range(10)]
    assert any(children)
    assert all(not p.layout.validate(c) for c in children if c)
    assert saved == json.dumps([a,b])


def test_audit_uses_same_panel_without_touching_state(tmp_path):
    s, state = setup()
    after, results = s.step(state, 3)
    d.save(tmp_path, after, results[0][1], "held")
    path = tmp_path / "state.json"
    p.storage.save_json(path, after)
    before = path.read_bytes()
    d.audit(s, tmp_path, ["current", "clear"], 2, 800000, 2)
    assert before == path.read_bytes()
    reports = [json.loads(f.read_text()) for f in (tmp_path / "audit").glob("*.json")]
    assert len(reports) == 2 and reports[0]["groups"] == reports[1]["groups"]
    assert after["defense_operators"] and after["config"] == s.cfg


def test_adaptive_resumes_identically(tmp_path):
    s, state = setup(90, patience=6)
    a, b = tmp_path/"a", tmp_path/"b"
    for folder in (a, b):
        p.storage.save_json(folder/"state.json", state)
    p.run(s, a, 3, True, 42, 4)
    p.run(search(fixed(90, 2)), b, 1, True, 42, 1)
    p.run(search(fixed(90, 2)), b, 2, True, 42, 2)
    assert (a/"state.json").read_bytes() == (b/"state.json").read_bytes()


def test_failed_validation_is_not_rerolled():
    s, state = setup()
    def battle(base, recipe, seed, state=None):
        return fixed(94 if 60_000_003 <= seed < 60_000_006 else 80, 2)(base, recipe, seed, state)
    s.arena._battle = battle
    one, _ = s.step(state, 2)
    two, results = s.step(one, 2)
    assert two["phase"] == "DEFENSE" and "validation_start" not in results[0][1]


def test_switch_to_tournament_keeps_parents():
    s, state = setup()
    state.update(phase="ATTACK")
    one, _ = s.step(state, 2)
    parents = [i["pairs"] for i in one["islands"]]
    d.configure(one, dict(objective="tournament"))
    assert [i["pairs"] for i in one["islands"]] == parents
    assert s.step(one, 2)[0]["phase"] == "DEFENSE"


def test_spaced_quarry_preserves_inventory_and_front():
    from collections import Counter
    s, state = setup()
    base = state["bases"][0]
    def inventory(doc):
        return Counter((o["key"], o["level"]) for o in p.layout.board_of(doc)[1])
    for seed in range(5):
        child = d.defense_islands.quarry_seed(random.Random(seed), base, s.cfg, "rear")
        assert child and not p.layout.validate(child)
        assert inventory(child) == inventory(base)
        assert len(s.cells(child)) >= s.cfg["min_deploy_cells"]
        items = p.layout.board_of(child)[1]
        grid = p.base_genome.Grid(p.layout.board_of(child)[0], items)
        occupied = set()
        for i, obj in enumerate(items):
            if obj["key"] in {"Wall", "Log Trap", "Mine", "Zap Trap"}:
                continue
            footprint = grid.footprint(i, obj["x"], obj["y"])
            assert all((x+dx, y+dy) not in occupied for x, y in footprint
                       for dx in (-1, 0, 1) for dy in (-1, 0, 1))
            occupied.update(footprint)

        def mean_x(key):
            xs = [o["x"] for o in items if o["key"] == key]
            return sum(xs)/len(xs)
        assert mean_x("Cannon") < mean_x("Wall") < mean_x("Small Hut")


def test_defense_lineages_resume_and_reset():
    s, state = setup(96, islands=True)
    first, _ = s.step(state, 2)
    assert first["defense_island_age"] == 1
    assert first["bases"][0] == state["bases"][0]
    assert first["bases"][1] != state["bases"][1]
    assert first["bases"][2] != state["bases"][2]
    assert "winner_island=elite" in s.stats and "new_bases=3" in s.stats
    restored = json.loads(json.dumps(first))
    direct, _ = s.step(first, 2)
    resumed, _ = search(fixed(96, 2)).step(restored, 2)
    assert resumed["bases"] == direct["bases"]
    assert resumed["defense_island_age"] == 2
    assert resumed["bases"][1] == first["bases"][1]
    d.configure(resumed, {"islands": False})
    assert "defense_island_age" not in resumed


def test_island_leader_resists_new_clear(monkeypatch):
    s, state = setup(91, islands=True)
    state["defense_stage"] = {"focus": "hall"}
    original = d.evaluate
    def evaluate(base, groups, batch, seeds, tournament):
        record = original(base, groups, batch, seeds, tournament)
        if base != state["bases"][0]:
            record["profile"]["hall"].update(damage=89)
            record["profile"]["champion:1"].update(damage=100, clear=1)
        return record
    monkeypatch.setattr(d, "evaluate", evaluate)
    after, _ = s.step(state, 2)
    assert after["bases"][0] == state["bases"][0]


def test_explorer_can_cross_a_valley_but_cannot_displace_leader():
    def entry(name, damage, rejected=0):
        return dict(base=name, profile={"hall": dict(damage=damage, rejected=rejected)})
    rows = [entry("leader", 80), entry("meta", 85), entry("explore", 90),
            entry("worse", 95), entry("invalid", 99, 1)]
    def keep(child, resets, seed):
        return d.defense_islands.survivors(
            rows, [[], [3], [child]], rows[0], resets, random.Random(seed),
            lambda r: r["profile"]["hall"]["damage"], {})
    assert keep(3, set(), 1) == ["leader", "meta", "worse"]
    assert keep(3, set(), 2) == ["leader", "meta", "explore"]
    assert keep(3, {2}, 2) == ["leader", "meta", "worse"]
    assert keep(4, {1}, 2) == ["leader", "worse", "explore"]


@pytest.mark.parametrize("damage,other,expected", [
    (61, None, "baseline_rejected"), (88, None, "-"), (61, "champion:1", "-")])
def test_baseline_rejection_handoff(monkeypatch, tmp_path, damage, other, expected):
    s, state = setup(damage, islands=True)
    state["defense_stage"] = {"focus": "baseline", "stall": 5}
    original = d.evaluate

    def evaluate(*args):
        record = original(*args)
        record["profile"]["baseline"].update(rejected=1, damage=48)
        if other:
            record["profile"][other]["rejected"] = 1
        return record

    monkeypatch.setattr(d, "evaluate", evaluate)
    after, results = s.step(state, 2)
    assert s.event == expected
    assert "rejected_groups=baseline" in s.stats
    assert "validation_start" not in results[0][1]
    assert not after.get("protection")
    if expected == "-":
        assert after["phase"] == "DEFENSE"
        return
    assert after["phase"] == "ATTACK" and after["cycle"] == 2
    assert after["bases"][0] == results[0][1]["base"]
    assert "defense_stage" not in after
    d.save(tmp_path, after, results[0][1], expected)
    assert (tmp_path/"defense/last_baseline_rejected.json").exists()
    assert not (tmp_path/"defense/last_held.json").exists()
    assert not after["defense_records"]
    s.step(after, 2)


def test_damage_before_rejections_and_strict_hold():
    cfg = dict(d.DEFAULTS)
    good = dict(clear=0, damage=61, stars=1, two=0, rejected=0)
    bad = dict(clear=1, damage=100, stars=3, two=1, rejected=0)
    def rank(hall, count):
        record = dict(profile=dict(hall=hall, baseline=dict(good, damage=48, rejected=count)),
                      score=(0, 0, 0, 0))
        return d.selection(record, "all", {"baseline": {"damage": 48}}, cfg)
    assert rank(good, 0) < rank(good, 1) < rank(bad, 0)
    assert not d.passed(dict(good, rejected=1), cfg)


def test_rejected_drop_gets_countertrial_without_mutating_source():
    s, state = setup()
    base = state["bases"][0]
    order = dict(card="Super Giant", at=2500, late=True, x=-1, y=-1)
    pair = [dict(orders=[order]), dict(orders=[])]
    def batch(base, pairs, seeds):
        rows = []
        for candidate in pairs:
            failed = candidate[0]["orders"][0].get("late")
            score = (-1, 40, 0, 0, 0, 0) if failed else (0, 100, 0, 0, 3, 1)
            rows.append((score, [[0], []] if failed else [[], []], int(not failed), candidate))
        return rows
    r = d.training_record(s, base, {"baseline": [pair]}, batch, d.TRAIN, False)
    assert r["profile"]["baseline"]["rejected"] == 0
    assert r["profile"]["baseline"]["repaired"] == 1
    assert r["profile"]["baseline"]["damage"] == 100
    assert order["late"] and order["x"] == -1
    assert r["pair"][0]["orders"][0]["at"] == 2500


def test_rotation_rebases_and_preserves_stall_and_validation_history():
    s, state = setup(96, islands=True)
    state["defense_steps"] = d.ROTATE-1
    first, _ = s.step(state, 1)
    first["protection"] = {"golem": {"damage": 10}}
    first["defense_stage"]["failed"] = ["previous"]
    first["defense_stage"]["stall"] = 5
    second, results = s.step(first, 2)
    assert second["defense_panel"] == d.TRAIN.stop
    assert second["probes"] != first["probes"]
    assert second["recipes"] == first["recipes"]
    assert second["protection"]["golem"]["damage"] == 96
    assert second["defense_stage"]["failed"] == ["previous"]
    assert second["defense_stage"]["stall"] == 6
    assert "archive_profile" in results[0][1]
    assert "verify_clears=0/0" in s.stats
    resumed, _ = search(fixed(96, 2)).step(json.loads(json.dumps(first)), 1)
    assert resumed == second


def test_line_stagnation_and_adaptive_budget():
    m = d.defense_islands
    state = dict(defense_island_age=24, line_stalls=[0, 1, 12])
    rng = random.Random(4)
    assert m.schedule(state, rng, 3) == ([0, 1, 2], {2})
    state.update(line_stalls=[0, 24, 0], defense_island_age=25)
    assert m.schedule(state, rng, 3)[1] == {1}
    state.update(defense_island_age=27, line_stalls=[0, 0, 0], line_progress=[1, 0, 0])
    budgets = [m.schedule(state, rng, 3)[0] for _ in range(50)]
    assert all(len(b) == 3 for b in budgets)
    assert any(b.count(0) == 2 for b in budgets)
    state["defense_island_age"] = 26
    assert m.schedule(state, rng, 3)[0] == [0, 1, 2]


@pytest.mark.parametrize("style", d.defense_islands.STYLES)
def test_meta_layouts(style):
    s, state = setup()
    base = state["bases"][0]
    child = d.defense_islands.quarry_seed(random.Random(133), base, s.cfg, style)
    assert child and not p.layout.validate(child)
    assert len(s.cells(child)) >= s.cfg["min_deploy_cells"]


def test_phase_limit_is_not_a_win():
    s, state = setup(99, patience=20)
    state["phase_generation"] = 59
    after, _ = s.step(state)
    assert s.event == "defense_limit" and after["phase"] == "ATTACK"
