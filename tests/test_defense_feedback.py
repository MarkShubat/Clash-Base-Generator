"""Training feedback must not affect scores, holdouts or replay counts."""
import copy
import json
import random

from test_adaptive_pairs import search, p
from test_pair_defense import setup, fixed
import defense_feedback as f
import pair_defense as d


def targets(base):
    items = p.layout.board_of(base)[1]
    solid = [i for i, obj in enumerate(items) if obj["key"] != "Wall"
             and f.g.catalog()[obj["key"]]["kind"] != "trap"]
    a, b = next((i,j) for i in solid for j in solid if i != j and
                max(abs(items[i][k]-items[j][k]) for k in ("x","y")) <= 6)
    c = next(i for i in solid if i not in (a,b))
    wall = next(i for i,o in enumerate(items) if o["key"] == "Wall")
    return a,b,c,wall


def traced(base, recipe, seed, state=None):
    row = fixed(96, 2)(base, recipe, seed, state)
    a,b,c,wall = targets(base)
    start = sum(1 << i for i in (a,b,wall))
    row.update(zones={0: start if state else 0, 200: start}, observed=(),
               remaining=[0 if i in (a,b,wall) or (state and i == c) else 1
                          for i in range(len(row["remaining"]))])
    return row


def test_summary_and_mutations():
    s = search(traced)
    base = s.reference
    old = copy.deepcopy(base)
    a,b,c,wall = targets(base)
    pair = s.baseline
    row = (*s.arena.evaluate(base, pair, d.TRAIN, stars=True), pair)
    calls = s.arena.battles
    groups = {"golem": [pair], "ground": [pair]}
    hints = f.summarize(s, base, groups, [row,row], d.TRAIN, False)
    assert set(hints["first_wave"]) == {a,b}
    assert set(hints["critical_cluster"]) == {a,b}
    assert hints["second_wave"] == [c] and hints["breach"] == [wall]
    assert not f.summarize(s, base, groups, [row,row], range(60000000,60000003), False)
    assert calls == s.arena.battles
    hints["deny_deploy"] = [[20,20]]
    for op in f.OPS:
        results = [f.propose(s, base, {op: hints[op]}, {}, random.Random(i)) for i in range(12)]
        assert any(results), op
        for child, label in filter(None, results):
            assert label == op and child != base and not p.layout.validate(child)
            assert p.layout.count_report(child) == ({}, {})
    assert base == old


def test_successful_opening_and_family_weights():
    s = search()
    s.cells = lambda base: {(1,1)}
    a = targets(s.reference)[0]
    mask = 1 << a
    def row(x, score):
        order = dict(card="Super Giant", at=200, x=x, y=5, late=True)
        return ((0,score,1,0,2,1), [[],[]], 0, [dict(orders=[]),dict(orders=[order])])
    rows = [row(8,50),row(9,95),row(10,85)]
    groups = dict(golem=[r[3] for r in rows[:2]], hybrid=[rows[2][3]])
    s.arena.training_drops = lambda *args: [(({0:0,-1:mask},{0:mask,-1:mask}),
                                            ((),(0,)), ([],[]))]*3
    hints = f.summarize(s, s.reference, groups, rows, d.TRAIN, False)
    assert hints["deny_deploy"] == [(9,5),(10,5)]
    assert hints["first_wave"] == [a,a]
    assert "second_wave" not in hints


def test_resume_and_disable():
    s, state = setup(96, islands=True)
    s.arena._battle = traced
    state["defense"].pop("feedback")
    state["defense_stage"] = dict(stall=2)
    d.configure(state,{})
    assert state["defense_stage"]["stall"] == 2
    first, _ = s.step(state, 3)
    assert first["defense_hints"] and "guided_wins=0/0" in s.stats
    restored = json.loads(json.dumps(first))
    second, _ = s.step(first, 3)
    resumed, _ = search(traced).step(restored, 1)
    assert json.loads(json.dumps(second)) == resumed
    d.configure(restored, {"feedback":False})
    assert "defense_hints" not in restored
    off, _ = s.step(restored, 3)
    assert "feedback=0" in s.stats and "defense_hints" not in off


def test_rate_and_chaos():
    assert f.probability({}) == .25
    assert f.probability(dict(guided=(100,100),ordinary=(0,100))) == .35
    assert f.probability(dict(guided=(0,100),ordinary=(100,100))) == .10
    s = search()
    parents = [s.reference]*6
    def guided(base, roll):
        assert 0 <= roll < .25
        return base, "first_wave"
    for i in range(6):
        result = d.defense_islands.broad_trial(s, parents, i, random.Random(7), 0, guided)
        assert bool(result) == (i != 4)


def test_real_schedule_uses_feedback_without_extra_candidates():
    s, state = setup(96, islands=True)
    s.arena._battle = traced
    s.arena.result_limit = 8192
    for _ in range(2):
        state, rows = s.step(state, 4)
        assert len(rows) == 6
    assert state["feedback_history"]["guided"][1] > 0
    assert "feedback_rate=0.250" in s.stats
