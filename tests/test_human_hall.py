import copy
import json
import random
from collections import Counter

import pytest
from test_adaptive_pairs import search, p
from test_pair_defense import setup
import defense_geometry as geo
import human_hall as hall


def test_discovery(tmp_path, capsys):
    s = search()
    folder = tmp_path / "golem_quarry"
    folder.mkdir()
    assert hall.discover(s.reference, s.cells, tmp_path) == {}
    base = p.layout.engine_board(s.reference)
    (folder / "a.json").write_text(json.dumps(base))
    base["board"]["items"].reverse()
    (folder / "b.json").write_text(json.dumps(base))
    (folder / "bad.json").write_text("{")
    base["board"]["id"] = "DragonCliffDistrict"
    (folder / "wrong.json").write_text(json.dumps(base))
    assert len(hall.discover(s.reference, s.cells, tmp_path)) == 1
    assert capsys.readouterr().err.count("пропуск") == 2


def test_restart_add_and_remove(tmp_path, monkeypatch):
    root = tmp_path / "hall"
    monkeypatch.setattr(hall, "ROOT", root)
    folder = root / "golem_quarry"
    folder.mkdir(parents=True)
    run = tmp_path / "run"
    s = search()
    def resume(n):
        p.run(s, run, n, run.exists(), 32, 2, adaptive=True, no_pair_cache=True)
        return json.loads((run / "state.json").read_text())
    initial = resume(1)
    assert not s.humans
    (folder / "one.json").write_text(json.dumps(s.reference))
    before = resume(5)
    assert len(s.humans) == 1
    before["champions"] = [s.baseline]
    p.storage.save_json(run / "state.json", before)
    elite = (run / "best_base.json").read_bytes()
    after = resume(1)
    assert (run / "best_base.json").read_bytes() == elite
    for key in ("bases", "hall", "islands", "phase_generation", "champions"):
        assert after[key] == before[key]
    assert next(iter(after["human_runs"].values()))["benchmark"]["count"] == 1
    assert "human_guest" in after
    (folder / "two.json").write_text(json.dumps(s.random_base(random.Random(7))))
    after = resume(12)
    assert sorted(v["age"] for v in after["human_runs"].values()) == [1, 2]
    assert len(list((run / "human").glob("*.json"))) == 2
    for path in folder.glob("*.json"):
        path.unlink()
    assert "human_guest" not in resume(1)
    assert not s.humans


@pytest.mark.parametrize("op", [*geo.WALLS, *geo.GROUPS, "trap"])
def test_geometry(op):
    s = search()
    rng = random.Random(3)
    base = s.reference
    original = copy.deepcopy(base)
    child = None
    for _ in range(6):
        child = geo.mutate(s, base, rng, op)
        if child:
            break
        assert base == original
        base = s.random_base(rng)
        original = copy.deepcopy(base)
    assert child and not p.layout.validate(child)
    assert child != original
    def inventory(doc):
        return Counter((i["key"], i["level"]) for i in p.layout.board_of(doc)[1])
    assert inventory(child) == inventory(original)


def test_six_lines_resume():
    s, state = setup(96, islands=True)
    state.update(line_progress=[0]*3, line_stalls=[1]*3, defense_island_age=23)
    used = set()
    for _ in range(6):
        state, results = s.step(json.loads(json.dumps(state)), 2)
        fields = dict(v.split("=",1) for v in s.stats.split() if "=" in v)
        budget = list(map(int, fields["defense_budget"].split(",")))
        assert len(results) <= 6 and sum(budget) == 3
        used.update(i for i,n in enumerate(budget) if n)
    assert len(used) == 6

@pytest.mark.parametrize("count", [1, 2])
def test_new_run_with_humans(tmp_path, monkeypatch, count):
    s = search()
    monkeypatch.setattr(hall, "ROOT", tmp_path)
    for i in range(count):
        p.storage.save_json(tmp_path / "golem_quarry" / f"{i}.json", s.random_base(random.Random(i)))
    p.run(s, tmp_path / "new", 6, False, 1, 2)
    assert len(s.humans) == count and s.event == "human_training"
    assert "human_bases=" + str(count) in s.stats
