import unittest
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor

from rl.engine.capital import Battle, Drop


def command(t=0):
    return {"c": {"base": {"t": t}}}


class Worker:
    def __init__(self):
        self.calls = []

    def live_step(self, target, commands, **options):
        self.calls.extend(commands)
        return dict(frame=dict(tick=target, buildings=[]), contextFinished=False,
                    pendingCommands=0, commandApplied=[True] * len(commands),
                    scoreFinalized=False, stars=2, destruction=82,
                    defenseFrames=[[target, [[503000001, 0, 1]]]], spellFrames=[])


def battle(carry=False):
    req = dict(board=dict(items=[]), carry=[{}] if carry else [])
    rules = SimpleNamespace(district_remaining=lambda p, i, h, spent, b: sorted(spent),
                            carried_spells=lambda recipe, *_: recipe["orders"])
    engine = SimpleNamespace(end=8, rules=rules, cat={"modes": {"capital": {}}},
                             cards={}, library={})
    return Battle(engine, Worker(), req, {}, 50, 2,
                  [command(t) for t in range(2 + int(carry))],
                  [Drop("A", 1, 2), Drop("B", 2, 3)])


class TestCapital(unittest.TestCase):
    def test_order_precision_and_wait(self):
        b = battle(True)
        b.step(4, [Drop("B", 1/512, 4), Drop("A", 2, 1)])
        self.assertEqual([c["c"]["base"]["t"] for c in b.worker.calls], [0, 1, 2])
        self.assertEqual(b.worker.calls[1]["c"]["x"], 1281)
        b.step(8)
        self.assertEqual([x["card"] for x in b.result()["carry"]], ["B", "A"])
        self.assertEqual(b.result()["remaining"], [1])
        self.assertFalse(b.result()["score_finalized"])
        with self.assertRaises(ValueError):
            b.step(9)

    def test_no_partial_batch(self):
        b = battle()
        for target, drops in [(1, [Drop("A", 1, 2), Drop("B", 2, 3)]),
                              (2, [Drop("A", 1, 2)] * 2), (1, [Drop("A", -1, 0)]),
                              (0, []), (9, [])]:
            with self.assertRaises(ValueError):
                b.step(target, drops)
        self.assertEqual(b.worker.calls, [])
        with self.assertRaises(RuntimeError):
            b.result()
        b.step(8, [Drop("B", 1, 2)])
        self.assertEqual(len(b.result()["carry"]), 1)

    def test_rejected_command(self):
        b = battle()
        live = b.worker.live_step
        b.worker.live_step = lambda *a, **k: dict(live(*a, **k), commandApplied=[False])
        with self.assertRaises(RuntimeError):
            b.step(1, [Drop("A", 0, 0)])
        with self.assertRaises(RuntimeError):
            b.observe()

    def test_early_finish(self):
        b = battle()
        live = b.worker.live_step
        b.worker.live_step = lambda t, *a, **k: dict(live(min(t, 3), *a, **k), finalTick=min(t, 3), contextFinished=t >= 3,
                                                     scoreFinalized=True, destruction=100)
        b.step(8)
        self.assertEqual(b.result()["tick"], 3)

    def test_transient_trap(self):
        b = battle()
        b.spent.clear()
        live = b.worker.live_step

        def sample(t, *args, **kw):
            frame = live(t, *args, **kw)
            if t != 4:
                frame["defenseFrames"] = []
            return frame

        b.worker.live_step = sample
        b.step(8, [Drop("A", 1, 1)])
        self.assertEqual(b.result()["remaining"], [1])
        self.assertEqual(len(b.worker.calls), 1)

    def test_isolation(self):
        def simulate(x):
            b = battle()
            b.step(8, [Drop("A", x, 1)])
            return b.result()["carry"][0]["x"]
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(simulate, range(10))), list(range(10)))


class TestSchedule(unittest.TestCase):
    def test_terminal_boundary(self):
        from rl.verify import verify_orders
        plan = [(0, "A"), (4, "B"), (6, "C")]
        win = dict(tick=4, context_finished=True, score_finalized=True, stars=3, percent=100)
        self.assertEqual(verify_orders(plan, plan[:1], win, 1)["after_finish"], [4, 6])
        for sent in ([], plan[:2], [(0, "B")]):
            with self.assertRaises(AssertionError):
                verify_orders(plan, sent, win, 1)
        for change in (dict(context_finished=False), dict(score_finalized=False), dict(percent=99)):
            with self.assertRaises(AssertionError):
                verify_orders(plan, plan[:1], dict(win, **change), 1)


class TestAlignedReplay(unittest.TestCase):
    def test_wall_and_trap_at_stop(self):
        from rl.verify import sample_at
        ref = dict(frames=[dict(tick=4, buildings=[dict(id=10, hp=11000)]),
                           dict(tick=8, buildings=[])],
                   defenseFrames=[[4, [[503000001, 0, 1]]], [6, [[503000002, 0, 1]]]])
        self.assertEqual(sample_at(ref, {10: (42,)}, 4), ({42: 11000}, {1}))
        with self.assertRaises(AssertionError):
            sample_at(ref, {}, 5)


class TestBenchmark(unittest.TestCase):
    def test_stride_preserves_commands(self):
        from contextlib import nullcontext
        from rl.benchmark import live, summarize
        for stride in (0, 2):
            b = battle(True)
            engine = SimpleNamespace(borrow=False, session=lambda *args: nullcontext(b))
            row = dict(steps=[], ends=[], full_seconds=0., polls=0, poll_seconds=0., seconds=1., scores=[[2, 82]])
            live(engine, {}, {}, 42, {}, stride, row)
            self.assertEqual(b.sent, list(b.schedule))
            self.assertEqual(summarize([row], 1.)["battles_s"], 1.)
            self.assertEqual(len(row["steps"]), 3 if not stride else 5)

class TestInterval(unittest.TestCase):
    def test_transient_and_no_poll(self):
        b = battle()
        b.engine.interval = True
        targets = []
        original = b.worker.live_step

        def live(target, commands, **kw):
            self.assertTrue(kw["spent"])
            targets.append(target)
            return dict(original(target, commands), spentTrapIds=[503000002, 503000002])

        b.worker.live_step = live
        view = b.step(7, [Drop("A", 2, 3)], borrow=True)
        self.assertIs(view, b.snapshot)
        self.assertNotIn("spentTrapIds", view)
        self.assertIsNot(b.step(8), b.snapshot)
        self.assertEqual(targets, [7, 8])
        self.assertEqual(b.result()["remaining"], [1, 2])

    def test_missing_interval_is_fatal(self):
        b = battle()
        b.engine.interval = True
        with self.assertRaises(KeyError):
            b.step(8)
        with self.assertRaises(RuntimeError):
            b.observe()
