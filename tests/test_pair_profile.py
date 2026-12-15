import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))
from pair_profile import profile


class ProfileTest(unittest.TestCase):
    def test_modes(self):
        calls = []

        class Pool:
            def run(self, replay, ticks, **options):
                calls.append((ticks, options))
                return dict(stars=1, destruction=55)

        def make(probe):
            def battle(base, recipe, seed):
                return probe.run({}, (0, 2, 9), defenses=True, actor_ticks=[2, 9],
                                 actor_health=True, actor_visuals=True)
            return battle

        out = io.StringIO()
        with redirect_stdout(out):
            profile(Pool(), make, ({}, {}, 42), 2, 4)
        self.assertEqual(len(calls), 1 + 7 * 6)
        self.assertEqual(calls[1], ((), {}))
        self.assertEqual(calls[25][0], (0, 9))
        self.assertEqual(calls[31], calls[0])
        self.assertIn("G full_python", out.getvalue())
        self.assertIn("--", out.getvalue())
