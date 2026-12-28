import unittest
from collections import Counter
from collection26 import schedule


def catalog(n):
    rows = {"base": dict(default=True)}
    for i in range(n):
        rows[str(i)] = dict(default=False, source="internet", family="a")
    return rows


class TestSampling(unittest.TestCase):
    def test_single(self):
        rows = catalog(1)
        plan = schedule("s", rows, 0, {}, {"empty": 100})
        self.assertEqual([p[0] for p in plan], ["0"]*6+["base", None])
        self.assertEqual(sum(p[4] for p in plan), 1)

    def test_variants(self):
        rows = catalog(100)
        rows["b"] = dict(default=False, source="internet", family="b")
        for turn in range(100):
            jobs = schedule("s", rows, turn, {})
            self.assertEqual(sum(p[0]=="b" for p in jobs), 3)
            self.assertEqual(Counter(x[2] for x in jobs), dict(open=2,cap5=2,cap3=2,cap0=2))

    def test_weight(self):
        rows = catalog(50)
        rows["b"] = dict(default=False, source="other", family="b")
        n = sum(p[0]=="b" for i in range(500)
                for p in schedule("s", rows, 4*i, {}, {"other":3}))
        self.assertTrue(2150 < n < 2350)
        with self.assertRaises(ValueError):
            schedule("s", rows, 0, {}, {"other":0, "internet":0})

    def test_rotation(self):
        rows = catalog(4)
        for i in range(4):
            rows[str(i)]["family"] = str(i)
        plans = [schedule("s", rows, i, {"air": 5}) for i in range(4)]
        for group in zip(*plans):
            self.assertEqual(len(set(x[0] for x in group)), 1)
            self.assertEqual(len(set(x[2] for x in group)), 4)
