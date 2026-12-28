import unittest
import numpy as np
from rl.refusals import Refusals


class Receipts(unittest.TestCase):
    def test_wave(self):
        f = Refusals()
        f.record(183, 'Super Miner', 40, 9, 0, 511, False, ())
        for t in (184, 220, 247, 248):
            a = np.ones((50, 50))
            f.mask(a, t)
            self.assertEqual(a[9, 40], int(t == 248))
            self.assertEqual(a[9, 39], 1)
            self.assertEqual(a[40, 9], 1)
        self.assertFalse(Refusals().until)

    def test_spell_and_fallback(self):
        f = Refusals()
        f.record(9, 'Jump', 1, 0, 9, 7, True, ())
        self.assertFalse(f.until)
        a = np.array([[0, 1]])
        f.record(11, 'Super Miner', 1, 0, 7, 8, False, ((100, 120, 512),))
        f.mask(a, 12)
        self.assertEqual(a.tolist(), [[0, 1]])
        self.assertEqual(f.events[-1]['jumps'], [[100, 120, 512]])
