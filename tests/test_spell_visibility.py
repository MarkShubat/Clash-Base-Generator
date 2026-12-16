import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "tools")]

import army_genome
import base_genome


class SpellVisibilityTest(unittest.TestCase):
    def test_only_visible_buildings_are_spell_targets(self):
        catalog = base_genome.catalog()
        traps = [key for key, obj in catalog.items() if obj["kind"] == "trap"]
        self.assertTrue({"Zap Trap", "Spear Trap"}.issubset(traps))
        building = {"key": "Cannon", "x": 20, "y": 20}
        for key in traps + ["Wall"]:
            with self.subTest(key=key):
                items = [{"key": key, "x": 1, "y": 1}, building]
                rng = random.Random(1)
                recipe = army_genome.deploy(rng, 1, items, "wave", {"spell_first": 0, "spell_last": 10},
                                            set(), [], ["Lightning"], {})
                order = recipe["orders"][0]
                self.assertEqual((order["x"], order["y"]),
                                 (20 + (catalog["Cannon"]["width"] - 1) / 2,
                                  20 + (catalog["Cannon"]["height"] - 1) / 2))
