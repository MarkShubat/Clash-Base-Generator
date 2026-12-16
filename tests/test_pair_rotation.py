"""Synthetic pair search, no engine or APK required."""
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "tools")]
import pairs
import pair_islands as islands


def pair(t):
    return [dict(orders=[dict(card="u", x=9, y=9, at=t + k)]) for k in range(2)]


class Arena:
    battles = 0
    verify = 0

    def evaluate(self, base, attack, seeds):
        self.battles += len(seeds)
        rate = self.verify if len(seeds) == 3 else 0.5
        return (0, 98, 50, -10), [[], []], rate


class Rotation(unittest.TestCase):
    def setUp(self):
        s = self.search = pairs.Search.__new__(pairs.Search)
        s.arena = Arena()
        s.cells = lambda base: set()
        s.cfg = dict(cycle=dict(seed_from=1284, seeds=2, warmup=1, time=20,
                                distance=2, share=.15, radius=4, changes=2, bases=1),
                     army_mutation=dict(share=0), storage=dict(hall_attacks=4,
                     elite_bases=1, keep_states=2, folder_warn_mb=50))
        s.limits = dict(spells={}, units={"u": dict(spaces=1)}, troop_spaces=1)
        self.state = dict(generation=14, phase="ATTACK", phase_generation=14,
                          seed=1, bases=[{}], hall=[pair(1)], config=s.cfg, limits=s.limits,
                          islands=[dict(pairs=[pair(10*i+j+10) for j in range(4)])
                                   for i in range(9)])

    def test_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "state.json"
            path.write_text(json.dumps(self.state))
            pairs.run(self.search, folder, 1, True, 1, 2)
            mid = json.loads(path.read_text())
            self.assertEqual(mid["panel"], 1289)
            self.assertEqual(mid["phase"], "ATTACK")
            self.assertIn("verify_clears=0/", self.search.stats)
            self.assertIn("local=9 ", self.search.stats)
            self.assertTrue(all(i["archive"] for i in mid["islands"]))
            pairs.run(self.search, folder, 1, True, 1, 1)
            after = json.loads(path.read_text())
            self.assertEqual(after["panel"], 1296)
            self.assertEqual(after["stagnation"], 0)
            self.assertEqual(after, self.search.step(mid, 4)[0])
            self.assertEqual(json.loads((folder / "pre_rotation/state.json").read_text()), self.state)

    def test_defense_keeps_winning_panel(self):
        self.search.arena.verify = 2 / 3
        defense, _ = self.search.step(self.state)
        self.assertEqual(defense["phase"], "DEFENSE")
        self.assertEqual(defense["verify_seed"], 1293)
        self.search.arena.verify = 1 / 3
        with patch.object(pairs.base_genome, "mutate", return_value=None):
            attack, _ = self.search.step(defense)
        self.assertIn("verify_seed=1293", self.search.stats)
        self.assertEqual(attack["phase"], "ATTACK")
        self.assertEqual(attack["cycle"], 2)

    def test_local(self):
        parent = pair(18)
        child = islands.refine(random.Random(3), parent)
        self.assertEqual(parent, pair(18))
        self.assertEqual(sum(a != b for a, b in zip(parent, child)), 1)

    def test_review_changes_leader(self):
        def row(damage, full):
            return (0, damage, 0, -2), [[], []], full, pair(12)
        a, b = row(98, .5), row(99, 0)
        self.assertGreater(islands.rank(a), islands.rank(b))
        self.assertLess(islands.rank(islands.combine(a, row(70, 0))),
                        islands.rank(islands.combine(b, row(100, 1))))
        self.assertGreater(islands.rank(b), islands.rank(row(90, 0)))
