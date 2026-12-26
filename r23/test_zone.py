import unittest
from contextlib import contextmanager
from types import SimpleNamespace
import numpy as np
import zone
from rl.engine.capital import Battle, position
from rl.train import terrain_image
from rl.perf import terrain
from audit import probe


def fixture(mode):
    b = object.__new__(Battle)
    palette = {k: dict(group=k, w=1, h=1) for k in ('wall', 'hall', 'trap')}
    palette['secret'] = dict(group='tower', hidden=True, w=1, h=1)
    cat = dict(modes=dict(capital=palette), deployAreas={'test': (0, 25, 1, 1)})
    b.engine = SimpleNamespace(cat=cat, zone=zone, zone_cache=mode)
    items = [dict(key='wall', x=5, y=y) for y in range(50)]
    items.extend(dict(key=k, x=x, y=25) for k, x in [('trap', 1), ('secret', 2)])
    b.request = dict(board=dict(id='test', obstacles=[], items=items))
    b.hp = dict.fromkeys(range(len(items)), 100)
    return b


class Audit(unittest.TestCase):
    def test_jump_blind_r22(self):
        for mode in ('off', 'on', 'verify'):
            b = fixture(mode)
            for carry in ([], [dict(type='Jump', x=5, y=25, waves=1)]):
                b.request['carry'] = carry
                b.snapshot = dict(spellFrame=[0, carry])
                self.assertEqual(len(b.reachable()), 250)
                np.testing.assert_array_equal(terrain(b), terrain_image(b))
            del b.hp[25]
            self.assertEqual(len(b.reachable()), 2451)
            np.testing.assert_array_equal(terrain(b), terrain_image(b))

    def test_margin(self):
        b = fixture('off')
        items = b.request['board']['items']
        items[:] = [dict(key='hall', x=4, y=25)]
        cells = b.reachable()
        self.assertIn((0, 25), cells)
        self.assertEqual(len(cells), 1)
        items[0]['x'] = 5
        cells = b.reachable()
        self.assertNotIn((1, 21), cells)
        self.assertIn((1, 20), cells)

    def test_independent_probes(self):
        calls = []
        @contextmanager
        def session(*args):
            b = fixture('on')
            b.tick, b.failed, b.done, b.pending = 0, False, False, []
            b.snapshot, b.inventory = {}, {'unit': 1}
            def attempt(drop):
                cmd = position({'c': {}}, drop, 0, 50)['c']
                calls.append(cmd['x'])
                b.tick += 1
                return {} if cmd['x'] >= 6*512 else None
            b.try_drop = attempt
            yield b
        e = SimpleNamespace(session=session, cards={'unit': ('unit', 1, False)})
        rows = list(probe(e, {}, {}, 7, 0, 'unit', [(0, 25), (6, 25)]))
        self.assertEqual(calls[:5], [256, 0, 0, 511, 511])
        self.assertEqual([r['error'] for r in rows], ['false_positive']*5+['false_negative']*5)
