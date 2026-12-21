import importlib.util
import os
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

from rl.cpu_profile import breakdown, cpu_seconds
from collections import Counter


class TestProfile(unittest.TestCase):
    def test_totals(self):
        metrics = Counter(native_ns=700, step_ns=600, output_ns=100, decode_ns=50, update_ns=80)
        result = breakdown([dict(full_seconds=.000001, metrics=metrics)])
        self.assertEqual(result['residual_ns'], 70)
        self.assertEqual(result['other_native_ns'], 100)
        before = dict(workers=[dict(pid=1, cpuNs=10), dict(pid=2, cpuNs=20)])
        after = dict(workers=[dict(pid=2, cpuNs=1000000020), dict(pid=1, cpuNs=10)])
        self.assertEqual(cpu_seconds(before, after), 1)
        self.assertIsNone(cpu_seconds(before, dict(workers=[dict(pid=3, cpuNs=20)])))

    def test_delta(self):
        root = Path(os.getenv("ENGINE", Path(__file__).resolve().parents[2]))
        path = root / 'tools/clash-replay/clash_sim.py'
        if not path.exists():
            self.skipTest("engine checkout required")
        stub = ModuleType("run_standalone")
        stub.__getattr__ = lambda key: Path(".")
        spec = importlib.util.spec_from_file_location("test_sim", path)
        sim = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, run_standalone=stub):
            spec.loader.exec_module(sim)

        class Worker:
            live_version = delta_version = spent_version = 1
            def request(self, header, data, *args):
                if header.startswith('LOAD') or header.startswith('LIVE 1 '):
                    return dict(frame=dict(tick=int(header.startswith('LIVE')),
                                           buildings=[dict(id=9, hp=5, maxHp=10)]))
                assert int(header.split()[2]) & 256
                if args:
                    args[0].update(reply_bytes=100)
                return dict(frame=dict(tick=2, baseTick=1, count=1, changes=[[0,0,10]]),
                            profileNs=[100,120,40])
        s = sim.ReplaySession(Worker(), b'{}')
        s.delta = True
        first = s.live_step(1)
        s.metrics = {}
        second = s.live_step(2, spent=True)
        self.assertEqual(s.metrics['deltas'], 1)
        self.assertEqual(first['frame']['buildings'][0]['hp'], 5)
        self.assertEqual(second['frame']['buildings'][0]['hp'], 0)
        self.assertEqual(second['events'][0]['before'], 5)
        with self.assertRaises(sim.SimulationError):
            s.live_step(3, spent=True)
