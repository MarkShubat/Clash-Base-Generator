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

    def test_original_denominator(self):
        from rl.engine.guards import tesla_threshold
        pal = {k:dict(group=k) for k in ('hall','defense','trap','wall')}
        for total in range(2,101):
            items = [dict(key=k) for k in ['hall']+['defense']*(total-1)+['trap','wall']]
            for alive in range(1,total+1):
                threshold = tesla_threshold(pal,items,[1]*alive+[0]*(total-alive)+[0,1])
                needed = total//2+1-(total-alive)
                for n in {0,max(0,needed-1),max(0,needed)}:
                    self.assertEqual((100*n+alive-1)//alive >= threshold, 2*(total-alive+n)>total)

    def test_spell_exemption(self):
        b = Battle.__new__(Battle)
        b.revealed, b.hp, b.margin = {0}, {0:1}, 2
        b.engine = NS(cards={'unit':(0,1,False),'spell':(1,1,True)})
        b.request = dict(board=dict(items=[dict(x=39,y=7)]))
        cmd = dict(c=dict(x=42*512,y=9*512))
        self.assertTrue(b._shown_tesla(cmd,NS(card='unit')))
        self.assertFalse(b._shown_tesla(cmd,NS(card='spell')))

    def test_second_army_sees_last_tick_reveals(self):
        from rl.train import second_preview, image
        b = Battle.__new__(Battle)
        cells = {(x, 7) for x in range(30, 46)}
        palette = {'Mega Tesla':dict(w=2,h=2,group='defense',hidden=True),
                   'Trap':dict(w=1,h=1,group='trap',hidden=True)}
        b.engine = NS(cat={'modes':{'capital':palette}}, zone_cache='verify',
                      zone=NS(reachable=lambda *args:cells.copy()))
        items = [dict(key=k, x=30+3*i, y=7, level=4)
                 for i,k in enumerate(['Mega Tesla']*4+['Trap'])]
        b.request = dict(board=dict(items=items))
        b.snapshot = dict(actorFrame=(0,[]),actorVisualFrame=(0,[]))
        b.hp = {0:2400,1:2400,2:1040,4:1}
        b.revealed = frozenset({2})
        hist = np.zeros((3,50,50))
        for fast in (False,True):
            b.engine.incremental = fast
            before = image(b,hist)
            for pct in (50,51,99):
                state = dict(percent=pct,remaining=[2400,2400,1040,0,1])
                x = second_preview(b,hist,state)
                for i in range(5):
                    shown = i == 2 or (i < 2 and pct >= 51)
                    pos = 30+3*i
                    self.assertEqual(x[3,7,pos],int(shown))
                    self.assertEqual(x[0,7,pos],int(not shown))
                    self.assertEqual(x[4,7,pos]>0,shown)
                    self.assertEqual(x[10,7,pos]>0,shown)
                np.testing.assert_array_equal(before,image(b,hist))
                self.assertEqual(b.revealed,{2})

    def test_first_wave_threshold_while_still_playing(self):
        b = Battle.__new__(Battle)
        b.request = dict(board=dict(items=[dict(key=k) for k in
                         ('Mega Tesla','Trap','Mega Tesla','Mega Tesla')]))
        b.hp = {0:2400,1:1,2:2400}
        b.revealed = frozenset({0})
        b._first_wave_teslas(50)
        self.assertEqual(b.revealed,{0})
        b._first_wave_teslas(51)
        self.assertEqual(b.revealed,{0,2})
        b.revealed = frozenset()
        del b.hp[0]
        b._first_wave_teslas(52)
        self.assertEqual(b.revealed,{2})
        b.request['remaining'] = [0,1,2400,0]
        b.revealed = frozenset()
        b._first_wave_teslas(51)
        self.assertFalse(b.revealed)
