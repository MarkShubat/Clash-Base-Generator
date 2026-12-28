from types import SimpleNamespace as NS
import unittest
import numpy as np
from rl.engine.capital import Battle
from rl import perf, reactive


class Tesla(unittest.TestCase):
    def test_visibility_and_cache(self):
        from rl.train import terrain_image
        b = Battle.__new__(Battle)
        cells = {(x,y) for x in range(38,42) for y in range(6,10)}
        palette = {'Mega Tesla':dict(w=2,h=2,group='defense',hidden=True)}
        b.engine = NS(cat={'modes':{'capital':palette}}, zone_cache='on',
                      zone=NS(reachable=lambda *args:cells.copy()))
        b.request = dict(board=dict(items=[dict(key='Mega Tesla', x=39, y=7)]))
        b.hp = {0:2400}
        b.placed = {500000000:(0,)}
        b.garrison = NS(consume=lambda frames:None)
        b.spent = set()
        b.revealed = frozenset()
        for tick, visible in enumerate((False, True, True, False)):
            if tick == 3:
                b.hp = {}
            rows = [[500000000,0,0,-3,0]] if visible else []
            b._record(dict(commandApplied=[],pendingCommands=0,defenseFrames=[[tick,rows]]), [], tick)
            self.assertFalse(rows)
            self.assertEqual(reactive.visible_buildings(b), {0} if visible else set())
            self.assertEqual(len(b.reachable()),16-4*visible)
            self.assertIn((38,7),b.reachable())
            self.assertIs(b.reachable(),b.reachable())
            plane = perf.terrain(b)
            np.testing.assert_array_equal(plane,terrain_image(b))
            self.assertEqual(plane[3,7,39], int(visible))
            self.assertEqual(plane[0,7,39], int(not visible))
