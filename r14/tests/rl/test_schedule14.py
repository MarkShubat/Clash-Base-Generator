import json,unittest,tempfile,random
from pathlib import Path
from collections import Counter
from rl import raid14 as r
from rl.train import required,source_slot
class TestRaid14(unittest.TestCase):
    def test_schedule(self):
        for d in ['dragon_cliffs','golem_quarry']:
            c=Counter(r.task(d,i//8,i%8,r.PLAN) for i in range(100))
            self.assertEqual(c[None],70)
            self.assertEqual(c['inferno'],3 if d=='dragon_cliffs' else 0)
            self.assertEqual(c['air']+c['inferno'],5)
            self.assertEqual(c['nopekka'],3)
        custom=Counter(r.task("dragon_cliffs",i//8,i%8,{"air":30,"inferno":50,"sparky":20}) for i in range(100))
        self.assertEqual(custom,Counter(air=27,inferno=53,sparky=20))
        self.assertEqual(required('carts',1,['Siege Cart Squad']),('Siege Cart Squad',1))
        self.assertEqual(required('inferno',0,[]),('InfernoDragon',1))
    def test_rotation(self):
        for n in (4,5,7):
            pool=set(range(n))
            for m in range(4):
                self.assertEqual({r.human_id(pool,i,m,'district') for i in range(n)},pool)
                for turn in range(n):
                    self.assertEqual(sum(source_slot(turn,j)=='human' and (j+turn)%4==m for j in range(8)),1)
    def test_replays(self):
        with tempfile.TemporaryDirectory() as tmp:
            for default in (True,False):
                d={}
                for i in range(9):
                    row=dict(default=default,source='human',mode='cap5',board=str(default),score=[3,100,i],seed=i,
                             waves=[dict(stars=1 if i==8 else 2,pct=50+i)],cards=[[str(i)]])
                    r.archive(Path(tmp),'q',d,{},row,{})
                slots=next(iter(d['replays'].values()))
                self.assertEqual(len(slots),1 if default else 6)
                self.assertEqual(slots['best' if default else 'first']['seed'],7 if default else 0)
                for v in slots.values():
                    self.assertEqual(json.loads((Path(tmp)/v['file']).read_text())['pair']['seed'],v['seed'])
    def test_time(self):
        w=dict(commands=[[0,'Jump',1,2],[125,'Battle Ram',0,0],[180,'Battle Ram',1,1]],
               result=dict(stars=1,percent=60,hallDown=False),unused=0)
        b=r.behavior(dict(trace=[w]),['Jump'],62.5)[0]
        self.assertEqual((b['rapid'],b['early']),(1,[2,2,2]))
