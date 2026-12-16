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
