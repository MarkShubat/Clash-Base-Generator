import io
import unittest
from tools.skeleton_s0 import benchmark, parse


def replay(commands):
    return dict(layout=dict(kind="capital", board=dict(id="SkeletonParkDistrict")),
                trace=[dict(commands=commands)])


def win(seed):
    return dict(seed=seed, stars=3, percent=100, rejected=[], skipped=0)


class SkeletonTest(unittest.TestCase):
    def test_preserves(self):
        orders = parse(replay([[0,"Mega Sparky",1.2,2],[17,"Frost",3,4]]))[1]["orders"]
        self.assertEqual(orders[0]["x"], 1.2)
        self.assertEqual(orders[1]["at"], 17)

    def test_invalid(self):
        for commands in ([], [[0,"unknown",1,2]], [[0,"Frost",50,2]],
                         [[0,"Frost",1,2]]*2, [[i,"Mega Sparky",1,2] for i in range(3)]):
            with self.assertRaises(ValueError):
                parse(replay(commands))

    def test_second_wave(self):
        doc = replay([[0,"Mega Sparky",1,2]])
        doc["trace"] *= 2
        with self.assertRaises(ValueError):
            parse(doc)

    def test_seeds(self):
        calls = []
        benchmark(lambda k: calls.append(k) or win(k), 5, 10, 3, io.StringIO())
        self.assertEqual(calls, [5,5,5,10,11,12])

    def test_gate(self):
        for change in (dict(skipped=1), dict(rejected=[1]), dict(percent=99)):
            with self.assertRaises(ValueError):
                benchmark(lambda k: dict(win(k), **change), 5, 10, 1, io.StringIO())
