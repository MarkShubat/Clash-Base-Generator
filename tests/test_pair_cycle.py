import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))
import pairs as p  # noqa: E402


class PairTest(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def battle(base, recipe, seed, state=None):
            self.calls.append(state)
            percent = 100 if state or seed == 0 else 50
            return dict(percent=percent, survivor_hp=7, remaining=[100-percent],
                        rejected=recipe.get("bad", []), unrestored=[], formula=(0, percent))

        self.arena = p.Arena(battle, lambda r: ["spell"], 4)

    def test_hp(self):
        data = dict(actorFrames=[[9, [[1, 0, 0, 0, 345], [2, 0, 0, 0, 700], [3, 0, 0, 0, 0]]]],
                    actorVisualFrames=[[9, [[2, 1], [1, 0], [3, 0]]]])
        self.assertEqual(p.district.survivor_hp(data, 9), 3.45)

    def test_cache_and_skip(self):
        score, bad, full = self.arena.evaluate({}, [{}, {"bad": [2]}], [0, 1])
        self.assertEqual((score, bad, full), ((-0.5, 100, 10.5), [[], [2]], 1))
        self.arena.trial({}, [{}, {"other": True}], 1)
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self.arena.battles, 4)
        self.assertEqual(self.calls[-1], dict(remaining=[50], carry=["spell"]))

    def test_parallel_cache(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        barrier = Barrier(4)
        def battle(base, recipe, seed, state=None):
            if state:
                barrier.wait(timeout=3)
            return self.arena._battle(base, recipe, seed, state)
        arena = p.Arena(battle, lambda r: [], 4)
        with ThreadPoolExecutor(4) as pool:
            rows = list(pool.map(lambda n: arena.trial({}, [{}, {"n": n}], 1), range(4)))
        self.assertEqual(arena.battles, 5)
        self.assertEqual(len(rows), 4)

    def test_resume(self):
        def cells(base):
            return p.base_genome.approx_zone(*p.layout.board_of(base)[:2])

        search = p.Search(self.arena, cells, p.base_genome.load(), p.army.load())
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/"a", Path(tmp)/"b"
            p.run(search, a, 2, False, 1)
            lines = (a/"metrics.log").read_text().splitlines()
            self.assertEqual(sum(int(x.split("battles=")[1].split()[0]) for x in lines), len(self.calls))
            self.assertIn("new_pairs=0 ", lines[0])
            self.assertIn("leader_changed=0", lines[1])
            p.run(search, b, 1, False, 1)
            self.arena.cache.clear()
            p.run(search, b, 1, True, 99, workers=4)
            self.assertEqual((a/"state.json").read_bytes(), (b/"state.json").read_bytes())
            self.assertEqual(json.loads((a/"state.json").read_text())["generation"], 2)
            self.assertLessEqual(len(self.arena.cache), 4)
