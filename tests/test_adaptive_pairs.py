"""End-to-end synthetic runs, plus isolated spell, archive and budget checks."""
import copy
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))
import pairs as p
import pair_adaptive as policy
import pair_spells as spells
from pair_audit import audit, check_repeat


def mock_battle(base, recipe, seed, state=None):
    n = len(p.layout.board_of(base)[1])
    damage = 50 if state is None else 75 + (seed+len(recipe["orders"])) % 24
    return dict(percent=damage, stars=2, survivor_hp=50, remaining=[0]+[100-damage]*(n-1),
                building_hp=(n-1)*(100-damage), rejected=[], unrestored=[], formula=(2, damage))


def search(battle=mock_battle):
    arena = p.Arena(battle, lambda r: [], 2048)
    def cells(base):
        return p.base_genome.approx_zone(*p.layout.board_of(base)[:2])
    return p.Search(arena, cells, p.base_genome.load(), p.army.load())


class AdaptiveTest(unittest.TestCase):
    def test_spells(self):
        rng = random.Random(90)
        s = search()
        goals = spells.targets(s.reference)
        original = copy.deepcopy(s.baseline)
        for op in (*spells.OPS, "init", "fill"):
            for _ in range(50):
                r = spells.edit(rng, s.baseline[0], s.limits, goals, op, s.baseline[1])
                self.assertEqual(p.army.spaces(r, s.limits)[1], 7)
                self.assertFalse(p.army.problems(r, s.limits))
                self.assertEqual(r["orders"], sorted(r["orders"], key=lambda o: o["at"]))
                for o in r["orders"]:
                    self.assertTrue(0 <= o["at"] <= 3599 and 0 <= o["x"] <= 49 and 0 <= o["y"] <= 49)
        self.assertEqual(s.baseline, original)

    def test_timing_groups(self):
        rng = random.Random(725)
        delayed = early = 0
        for _ in range(2000):
            group = [dict(card="Graveyard") for _ in range(3)] + [dict(card="Heal")]
            spells.schedule(rng, group, [dict(at=5)])
            n = sum(o["at"] > 0 for o in group[:3])
            self.assertLessEqual(n, 1)
            delayed += n
            early += group[-1]["at"] <= 5
        self.assertTrue(140 < delayed < 260)
        self.assertTrue(1950 < early < 2000)

    def test_lightning(self):
        recipe = dict(orders=[dict(card="Lightning", x=0, y=0, at=t) for t in (0, 0, 400)])
        groups = dict(centers={0: (1, 2), 1: (5, 7), 2: (9, 9)})
        r = spells.finish_target(recipe, groups, [[100, 80, 1], [110, 85, 0]])
        self.assertEqual([o["x"] for o in r["orders"]], [5, 5, 0])
        self.assertEqual(recipe["orders"][0]["x"], 0)

    def test_budget(self):
        for seed in range(100):
            counts = policy.allocate(random.Random(seed), [{}]*10)
            self.assertEqual(sum(counts), 36)
            self.assertEqual(counts[-1], 3)
            self.assertTrue(all(2 <= n <= 6 for n in counts))

    def test_cache_and_replay(self):
        s = search()
        a = s.arena
        a.result_limit = 2
        args = (s.reference, s.baseline, [5, 6])
        self.assertEqual(a.evaluate(*args), a.evaluate(*args))
        self.assertEqual((a.battles, a.hits, a.misses), (4, 2, 2))
        check_repeat(a, *args[:2], 5)
        self.assertEqual(a.battles, 8)
        a.evaluate(*args[:2], [7])
        self.assertEqual(len(a.results), 2)
        a.evaluate(*args[:2], [5])
        self.assertEqual(a.misses, 4)

    def test_nondeterminism(self):
        def bad(*args):
            row = mock_battle(*args)
            row["survivor_hp"] = s.arena.battles
            return row
        s = search(bad)
        with self.assertRaises(ValueError):
            check_repeat(s.arena, s.reference, s.baseline, 9)

    def test_expansion(self):
        s = search()
        s.after_cells = lambda base, dead: {(4, 7), (0, 0)} if 0 in dead else set()
        available = policy.training_zone(s, s.reference, s.baseline[0], [4, 5], {(0, 0)})
        self.assertEqual(available, [(4, 7)])
        child = policy.advance(random.Random(8), s.baseline[1], s.limits["spells"], available)
        fixed = p.drops.snap(child, {(0, 0)}, s.limits["spells"])
        self.assertTrue(any(o.get("late") and (o["x"], o["y"]) == (4, 7) for o in fixed["orders"]))

    def test_archive(self):
        def row(first, second, full):
            return (0, 99, 0, 0), [], full, [dict(orders=[first]), dict(orders=[second])]
        rows = [row(1, 2, 1), row(1, 2, 1), row(2, 3, 0), row(2, 4, .5)]
        self.assertEqual(policy.opening_archive(rows), [dict(orders=[2])])

    def test_migrate_resume_and_cache_equivalence(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/"a", Path(tmp)/"b"
            legacy = search()
            p.run(legacy, a, 1, False, 19)
            old = (a/"state.json").read_bytes()
            b.mkdir()
            (b/"state.json").write_bytes(old)
            s = search()
            p.run(s, a, 5, True, 19, 4, adaptive=True)
            self.assertGreater(s.arena.hits, 0)
            self.assertEqual(old, (a/"pre_adaptive/state.json").read_bytes())
            p.run(search(), b, 2, True, 19, 1, adaptive=True, no_pair_cache=True)
            p.run(search(), b, 3, True, 19, 2)
            self.assertEqual((a/"state.json").read_bytes(), (b/"state.json").read_bytes())
            state = p.layout.read_json(a/"state.json")
            self.assertEqual(state["islands"][-1]["name"], "chaos")
            self.assertEqual(len(state["islands"]), 10)
            self.assertIn("unique_spells1=", s.stats)
            self.assertIn("island_review_clears=", s.stats)
            for island in state["islands"]:
                self.assertEqual(len(island["pairs"]), 4)
                for pair in island["pairs"]:
                    for r in pair:
                        self.assertFalse(p.army.problems(r, s.limits))

    def test_defense_then_new_cycle(self):
        s = search()
        state = s.start(4)
        state["adaptive"] = 1
        s.arena.evaluate = lambda *args: ((0, 100, 10, 0), [[], []], 1)
        defense, _ = s.step(state, 3)
        self.assertEqual(defense["phase"], "DEFENSE")
        self.assertNotIn("islands", defense)
        self.assertNotIn("openings", defense)
        champions = copy.deepcopy(defense["champions"])
        s.arena.evaluate = lambda *args: ((0, 90, 0, -50), [[], []], 0)
        attack, _ = s.step(defense, 3)
        self.assertEqual(attack["cycle"], 2)
        attack, _ = s.step(attack, 3)
        attack, _ = s.step(attack, 3)
        self.assertEqual(len(attack["islands"]), 10)
        self.assertEqual(attack["champions"], champions)
        self.assertIn("champion:1", s.stats)

    def test_holdout_and_audit(self):
        def win(base, recipe, seed, state=None):
            row = mock_battle(base, recipe, seed, state)
            if state:
                row.update(percent=100, stars=3, remaining=[0]*len(row["remaining"]), building_hp=0)
            return row
        s = search(win)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            p.run(s, folder, 1, False, 3, 4, adaptive=True)
            self.assertEqual(s.event, "confirmed")
            self.assertIn("confirmed_origin=", s.stats)
            old = (folder/"state.json").read_bytes()
            path = folder/"champions/000001.json"
            doc = json.loads(path.read_bytes())
            self.assertEqual(doc["verify_seed"], 10_000_003)
            doc.pop("verify_seed")
            doc.pop("champions")
            path.write_text(json.dumps(doc))
            log = folder / "metrics.log"
            with log.open("a") as stream:
                for n in range(2, 2103):
                    print(f"{n} score=(0, 90)", file=stream)
            p.storage.record_metrics(folder, "2103 score=(0, 92)")
            p.storage.record_metrics(folder, "2103 score=(0, 93)")
            lines = log.read_text().splitlines()
            self.assertEqual(len(lines), 250)
            self.assertTrue(lines[0].startswith("1854 "))
            self.assertEqual(lines[-1], "2103 score=(0, 93)")
            audit(s.arena, folder, [1], 4, 700000, "test")
            report = p.layout.read_json(next((folder/"audit").glob("*.json")))
            self.assertEqual(report["summary"]["clears"], 100)
            self.assertEqual(len(report["original"]), 3)
            self.assertEqual(old, (folder/"state.json").read_bytes())
            with self.assertRaises(ValueError):
                audit(s.arena, folder, [1], 1, 1292, "test")
            with self.assertRaises(ValueError):
                audit(s.arena, folder, [1], 1, 10_000_003, "test")


def test_troop_freedom_and_spell_preservation():
    rng = random.Random(41)
    limits = p.army.load()
    zone = {(i, 2) for i in range(25)}
    cards = ["Super Giant"] * 8 + ["Mega Sparky"]
    plans = [p.army_genome.troop_plan(rng, cards, zone, limits, style)
             for style in ("lead", "free", "waves") for _ in range(40)]
    assert all(plan[0]["card"] == "Mega Sparky" and plan[0]["at"] <= 40
               and all(o["at"] > plan[0]["at"] for o in plan[1:]) for plan in plans[:40])
    assert max(len({o["x"] for o in plan}) for plan in plans) == len(cards)
    assert any(plan[0]["card"] != "Mega Sparky" for plan in plans[40:])
    assert any(max(o["at"] for o in plan) > 3000 for plan in plans[:40])
    assert all(0 <= o["at"] <= p.district.attack.LAST for plan in plans for o in plan)
    spells = [dict(card="Graveyard", x=9, y=10, at=0), dict(card="Frost", x=2, y=4, at=3)]
    wave = dict(orders=spells + plans[0])
    before = copy.deepcopy(wave)
    for _ in range(100):
        child = p.army_genome.redeploy(rng, wave, limits, zone)
        assert [o for o in child["orders"] if o["card"] in limits["spells"]] == spells
        assert p.army.counts(child) == p.army.counts(wave)
        assert child["orders"] == sorted(child["orders"], key=lambda o: o["at"])
    assert wave == before


def test_legacy_drop_config_resume(tmp_path):
    s = search()
    state = copy.deepcopy(s.start(33))
    state["config"]["random_attack"].update(points=3, drop_ticks=600)
    p.storage.save_json(tmp_path/"state.json", state)
    p.run(s, tmp_path, 1, True, 33)
    assert p.layout.read_json(tmp_path/"pre_deployment/state.json") == state
    assert p.layout.read_json(tmp_path/"state.json")["config"] == s.cfg
    state["config"]["random_attack"]["points"] = 4
    p.storage.save_json(tmp_path/"state.json", state)
    with unittest.TestCase().assertRaises(ValueError):
        p.run(s, tmp_path, 1, True, 33)
