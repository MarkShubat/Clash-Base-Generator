import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))
import pairs as p
import pair_meta as m


class MetaTest(unittest.TestCase):
    def test_rosters(self):
        rng = random.Random(13)
        limits = p.army.load()
        haste = 0
        for kind in m.NAMES:
            for n in range(400):
                for wave in range(2):
                    cards, spells = m.roster(rng, kind, wave, n % 4, limits)
                    recipe = dict(orders=[dict(card=c) for c in cards + spells])
                    self.assertFalse(p.army.problems(recipe, limits))
                    if kind == "hybrid" and not wave:
                        self.assertEqual(cards, ["Rocket Balloon Squad"] * 16 + [m.MINIONS])
                        self.assertEqual(spells, [m.HASTE, m.GRAVE, m.GRAVE])
                        continue
                    self.assertEqual(p.army.spaces(recipe, limits)[0], 250)
                    role = ("golem", "sparky")[n % 2] if kind == "hybrid" else kind
                    if kind == "dragons":
                        if not wave or n % 4 >= 2:
                            self.assertIn(cards.count("Super Dragon"), [2, 3])
                            self.assertTrue(set(m.AIR) <= set(cards))
                            self.assertEqual(spells, [m.FROST if wave else m.HASTE, m.GRAVE, m.GRAVE])
                            continue
                        role = ("golem", "sparky")[n % 4]
                    if role == "ground":
                        self.assertTrue({m.HOG, m.MINER} <= set(cards))
                        self.assertLessEqual(cards.count(m.PEKKA), 1)
                        self.assertIn(spells, [[m.GRAVE]*3, [m.GRAVE]*2+[m.FROST]])
                    elif role == "golem":
                        self.assertIn("Mountain Golem", cards)
                        if n % 4 < 2:
                            self.assertEqual(cards[1:], [m.GIANT, m.PEKKA, m.PEKKA])
                        if wave:
                            self.assertIn(spells, [[m.FROST]*2, [m.FROST, m.GRAVE]])
                        else:
                            self.assertIn(spells, [[m.HASTE, m.FROST], [m.HASTE, m.GRAVE, m.GRAVE]])
                    else:
                        self.assertEqual(cards[0], "Mega Sparky")
                        self.assertTrue(set(cards[1:]) <= set(m.SUPPORT))
                        if wave:
                            self.assertIn(spells, [[m.FROST]*2, [m.FROST, m.GRAVE, m.GRAVE]])
                        else:
                            haste += m.HASTE in spells
        self.assertTrue(330 < haste < 390)

    def test_legacy_balloon_child(self):
        wave = {"orders": [dict(card=m.BALLOON, at=10, x=1, y=2)] * 16}
        full = p.pair_islands.fill_wave(random.Random(5), wave, p.army.load())
        self.assertEqual(p.army.spaces(full, p.army.load()), (250, 0))
        self.assertEqual(len(wave["orders"]), 16)

    def test_four_to_nine(self):
        self.check_resume(4, "pre_meta")

    def test_eight_to_nine(self):
        self.check_resume(8, "pre_dragons")

    def check_resume(self, count, backup_name):
        arena = p.Arena(None, None, 4)
        arena.evaluate = lambda *args: ((0, 87, 10, -100), [[], []], 0)
        search = p.Search(arena, lambda b: p.base_genome.approx_zone(*p.layout.board_of(b)[:2]),
                          p.base_genome.load(), p.army.load())
        state, _ = search.step(search.start(4))
        state["islands"] = state["islands"][:count]
        for island in state["islands"]:
            island.pop("name")
            island["stall"] = 10
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            p.storage.save_json(folder/"state.json", state)
            p.run(search, folder, 1, True, 4)
            backup = p.layout.read_json(folder/backup_name/"state.json")
            saved = p.layout.read_json(folder/"state.json")
            self.assertEqual(backup, state)
            self.assertEqual(saved["bases"], state["bases"])
            self.assertEqual(len(saved["islands"]), 9)
            for i, old in enumerate(state["islands"]):
                self.assertEqual(saved["islands"][i]["pairs"], old["pairs"])
                self.assertEqual(saved["islands"][i]["stall"], 11)
            saved["islands"][7]["stall"] = p.pair_islands.PATIENCE[7]-1
            next_state, _ = search.step(saved)
            self.assertEqual(search.event, "restart_islands_7")
            for pair in next_state["islands"][7]["pairs"][1:]:
                self.assertEqual(sum(o["card"] == "Rocket Balloon Squad"
                                     for o in pair[0]["orders"]), 16)
