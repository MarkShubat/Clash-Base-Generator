import unittest,sys
from pathlib import Path
from types import SimpleNamespace
from rl.train import source_slot,required
class TestR12(unittest.TestCase):
    def test_sources(self):
        for turn in range(32):
            row=[source_slot(turn,j) for j in range(8)]
            self.assertEqual(row.count('human'),4)
            self.assertEqual(row.count('mutation'),2)
            self.assertEqual(row.count('champion'),2)
        for m in range(4):
            self.assertEqual(sum(source_slot(t,(m-t)%4)=='human' for t in range(8)),4)
    def test_directions(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'sim'))
        from run_attack import install_log_directions
        native=SimpleNamespace(layout=lambda *a:({'traps':[dict(id=503000000+i,aim_angle=0) for i in range(4)]},))
        install_log_directions(native)
        install_log_directions(native)
        req=dict(kind='capital',board=dict(items=[dict(key='Log Trap',mode=m) for m in ('ne','se','sw','nw')]))
        traps=native.layout(req,None,None)[0]['traps']
        self.assertEqual([x['trapd'] for x in traps],[0,1,2,3])
        self.assertFalse(any('aim_angle' in x for x in traps))
    def test_tasks(self):
        self.assertEqual(required('air',0,[]),(None,0))
        self.assertEqual(required('golem',0,[]),('Mountain Golem',1))
        self.assertEqual(required('policy',0,[]),(None,0))
