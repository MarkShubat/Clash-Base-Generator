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
            return dict(percent=percent, survivor_hp=7, remaining=[100-percent], building_hp=100-percent,
                        rejected=recipe.get("bad", []), unrestored=[], formula=(0, percent))

        self.arena = p.Arena(battle, lambda r: ["spell"], 4)

    def test_hp(self):
        data = dict(actorFrames=[[9, [[1, 0, 0, 0, 345], [2, 0, 0, 0, 700], [3, 0, 0, 0, 0]]]],
                    actorVisualFrames=[[9, [[2, 1], [1, 0], [3, 0]]]])
        self.assertEqual(p.district.survivor_hp(data, 9), 3.45)

    def test_cache_and_skip(self):
        score, bad, full = self.arena.evaluate({}, [{}, {"bad": [2]}], [0, 1])
        self.assertEqual((score, bad, full), ((-0.5, 100, 10.5, 0), [[], [2]], 1))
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

    def phased_search(self):
        def cells(base):
            return p.base_genome.approx_zone(*p.layout.board_of(base)[:2])

        return p.Search(self.arena, cells, p.base_genome.load(), p.army.load())

    def test_legacy_and_phase_transitions(self):
        search = self.phased_search()
        state = search.start(3)
        state["generation"] = 262
        original = state["bases"][0]
        outcomes = {2: 1, 3: 1/3}

        def evaluate(base, pair, seeds):
            full = outcomes[len(seeds)] if base == original else 0
            return (0, 90 + 10 * full, 2, 0), [[], []], full

        self.arena.evaluate = evaluate
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            p.storage.save_json(folder/"state.json", state)
            p.storage.save_json(folder/"elite_1.json", {"base": original})
            def resume():
                p.run(search, folder, 1, True, 999, workers=2)
                return p.layout.read_json(folder/"state.json")

            first = resume()
            self.assertEqual(first["generation"], 263)
            self.assertEqual(first["phase"], "ATTACK")
            self.assertEqual(first["bases"], state["bases"])
            self.assertEqual(p.layout.read_json(folder/"best_base.json"), original)
            outcomes[3] = 2/3
            second = resume()
            self.assertEqual(second["phase"], "DEFENSE")
            self.assertTrue(second["champions"])
            self.assertEqual(p.layout.read_json(folder/"best_attack.json"), second["hall"][0])
            self.assertTrue((folder/"champions/000264.json").exists())
            third = resume()
            self.assertEqual(third["phase"], "ATTACK")
            self.assertEqual(third["cycle"], 2)
            self.assertNotEqual(third["bases"][0], original)
            self.assertEqual(third["hall"], second["hall"])
            self.assertEqual(third["champions"], second["champions"])
            self.assertEqual(p.layout.read_json(folder/"legacy/state.json"), state)
            self.assertEqual(p.layout.read_json(folder/"legacy/elite_1.json")["base"], original)

    def test_island_resume_and_exchange(self):
        search = self.phased_search()
        state = search.start(5)
        state.update(generation=100, phase="ATTACK", phase_generation=19, peak=[0, 0, 80, 1])
        self.arena.evaluate = lambda *args: ((0, 80, 1, -200), [[], []], 0)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            p.storage.save_json(folder/"state.json", state)
            p.run(search, folder, 1, True, 5, workers=2)
            self.assertEqual(p.layout.read_json(folder/"pre_islands/state.json"), state)
            saved = p.layout.read_json(folder/"state.json")
            self.assertEqual([len(i["pairs"]) for i in saved["islands"]], [4]*9)
            self.assertIn("unique_armies=", search.stats)
            self.assertEqual(search.step(saved, 1), search.step(saved, 4))

    def test_restart_keeps_target_and_elite(self):
        search = self.phased_search()
        state = search.start(9)
        self.arena.evaluate = lambda *args: ((0, 77, 1, -100), [[], []], 0)
        state, _ = search.step(state)
        for i, island in enumerate(state["islands"]):
            island["stall"] = p.pair_islands.PATIENCE[i] - 1
        self.arena.evaluate = lambda *args: ((0, 77, 9, -90), [[], []], 0)
        updated, results = search.step(state)
        self.assertEqual(search.event, "restart_islands_0_1_2_3_4_5_6_7_8")
        self.assertEqual(updated["bases"], state["bases"])
        self.assertEqual(updated["hall"][0], results[0][1]["pair"])
        self.assertEqual(updated["damage_stagnation"], 1)
        self.assertEqual(updated["stagnation"], 0)
        for old, new in zip(state["islands"], updated["islands"]):
            self.assertEqual(new["pairs"][0], old["pairs"][0])
            self.assertEqual(len(new["pairs"]), 4)
            self.assertEqual(new["stall"], 0)

    def test_damage_before_building_hp_before_survivors(self):
        def rank(damage, left, survivors):
            return p.pair_islands.rank(((0, damage, survivors, -left), [], 0, []))
        self.assertGreater(rank(87, 800, 0), rank(87, 15000, 1650))
        self.assertGreater(rank(88, 15000, 0), rank(87, 800, 1650))

    def test_historical_champion_blocks_defense(self):
        search = self.phased_search()
        state = search.start(8)
        champion = state["hall"].pop()
        champion[0]["name"] = "historical"
        state.update(phase="DEFENSE", champions=[champion])
        self.arena.evaluate = lambda base, pair, seeds: (
            (0, 100, 10, 0), [[], []], int(pair[0]["name"] == champion[0]["name"]))
        updated, _ = search.step(state)
        self.assertEqual(updated["phase"], "DEFENSE")
