import unittest
from rl.engine.guards import Garrison, resume
from types import SimpleNamespace


class TestGuardHistory(unittest.TestCase):
    def setUp(self):
        self.req = dict(board=dict(items=[dict(key="Super Giant Post", x=4, y=6)]))
        self.g = Garrison(self.req)
        self.native = SimpleNamespace(resume_district=lambda *args: None)

    def frame(self, *actors):
        return dict(
            actorFrame=[
                0,
                [[i, 76000005, 2048, 3840, hp, 440000] for i, hp, side in actors],
            ],
            actorVisualFrame=[0, [[i, side] for i, hp, side in actors]],
        )

    def test_identity(self):
        self.g.capture(4, self.frame((1, 120, 1), (2, 440000, 0)))
        self.g.capture(68, self.frame((3, 440000, 1), (1, 120, 1)))
        rows = self.g.finish(self.frame((2, 440000, 0), (3, 150, 1)), 200, [0])
        self.assertEqual([r["hp"] for r in rows], [0, 150])
        doc = dict(level=dict(buildings=[dict(id=500000000)]))
        resume(doc, self.req, dict(guards=rows), self.native, {}, None)
        self.assertEqual([r["remove"] for r in doc["districtGuards"]], [1])

    def test_early_stop(self):
        f = self.frame((1, 120, 1))
        self.g.capture(4, f)
        rows = self.g.finish(f, 51, [100])
        self.assertEqual([r["hp"] for r in rows], [120, None])

    def test_missing_history(self):
        with self.assertRaises(ValueError):
            resume(dict(level=dict(buildings=[])), self.req, {}, self.native, {}, None)

    def test_missing_spawn(self):
        with self.assertRaises(RuntimeError):
            self.g.finish(self.frame(), 90, [100])

    def test_thrower_counter_is_private(self):
        g = Garrison(dict(board=dict(items=[dict(key="Goblin Thrower")])))
        frames = [[10, [[500000000, 0, 0, -2, 3], [503000001, 0, 1, -1, 0]]]]
        g.consume(frames)
        self.assertEqual(frames, [[10, [[503000001, 0, 1, -1, 0]]]])
        self.assertEqual(
            g.mines(self.frame(), [12]), ([dict(id=500000000, ammo=3)], [])
        )

    def test_invalid_ammo(self):
        for count in (-1, 6, True):
            with self.assertRaises(ValueError):
                resume(
                    dict(level=dict(buildings=[])),
                    dict(board=dict(items=[dict(key="Goblin Thrower")])),
                    dict(throwers=[dict(id=500000000, ammo=count)], goblins=[]),
                    self.native,
                    {500000000: None},
                    None,
                )
