import unittest
from rl import seeds27


class Seeds(unittest.TestCase):
    def test_pairs(self):
        for i in range(0, 2048, 2):
            a, b = (seeds27.raid_seed(j, True) for j in (i, i+1))
            self.assertEqual(a, b)
            self.assertEqual(seeds27.raid_seed(i, False), i)
            self.assertNotEqual(seeds27.derive(i, "policy"), seeds27.derive(i+1, "policy"))
            self.assertEqual(len(set(seeds27.read(seeds27.fields(a)))), 2)

    def test_legacy(self):
        self.assertEqual(seeds27.read(dict(seed=0)), [0, 0])
        for bad in (dict(seed=1, waveSeeds=[1, 1]), dict(seed=1, seedSchema=2),
                    dict(seed=True), dict(seed=1, seedSchema=2, waveSeeds=[3, 4])):
            with self.assertRaises(ValueError):
                seeds27.read(bad)
