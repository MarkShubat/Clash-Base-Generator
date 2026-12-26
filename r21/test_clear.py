import unittest
from unittest.mock import patch
import torch
import numpy as np
from rl import train,perf,objective,waves
from rl.transfer import Transfer

class TestClear(unittest.TestCase):
    def test_risk(self):
        fail=(0,1,0)
        win=(3,100,0)
        stable=(2,99,0)
        self.assertEqual(objective.clear_targets([stable,fail,win,stable,win,win]),[0,0,.5,-.5,0,0])
        for n in [0,1,3,60,200]:
            scores=[win,stable]*n+[fail,stable]*(200-n)
            self.assertEqual(sum(objective.clear_targets(scores)[::2]),n*.5)
        with self.assertRaises(ValueError):objective.clear_targets([win])

    def test_budget(self):
        m=Transfer()
        rows=[(0,[0,0,0,0,1],[True,False],[0],0,[True,True])]
        r=dict(source='human',default=False,verified=True,score=[3,100],style='policy')
        for i in range(64):
            m.add(('d','board',str(i%4)),dict(r,seed=i),rows)
            m.take()
        self.assertEqual(m.count,8)
        m.add(('d','other','open'),r,rows)
        self.assertTrue(m.take())
        self.assertEqual(m.events[-1]['key'][1],'other')

    def test_ppo(self):
        torch.set_num_threads(1)
        net=train.Policy(3)
        opt=torch.optim.Adam(net.parameters())
        sp=torch.tensor([True,False,False])
        x=np.zeros((train.CHANNELS,50,50),np.float16)
        rows=[]
        for phase in [0,1]:
            f=np.zeros(20,np.float32)
            f[-5],f[-1]=phase,1
            rows.append((x,f,np.array([0,1,0,0],bool),np.array([1,0,0,0,0,0]),0.,np.array([0,1,1,0],bool)))
        m=Transfer()
        m.add(('d','b','cap5'),dict(verified=True,source='human',default=False,score=[3,100],style='sparky_haste',taskWaves=[1,2]),rows,['a','Mega Sparky','b'])
        demo=m.take()
        self.assertEqual(demo.core,[True,True])
        records=[{},{}]
        with patch.object(perf,'FAST',True),patch.object(perf,'EPOCHS',2):
            train.learn(net,opt,[((3,100,0),rows,0),((2,90,0),rows[:1],0)],sp,[],[.5,-.5],demo,records)
        for r,t in zip(records,[.5,-.5]):
            for n,v,a in r['ppo21']:
                if n:self.assertAlmostEqual(v+a,t,places=5)
        self.assertEqual(records[1]['ppo21'][2],[0,None,None])

    def test_mask(self):
        net=train.Policy(3)
        seen=[]
        with torch.no_grad():
            z=perf.encode(net,torch.zeros(1,train.CHANNELS,50,50))[1]
            perf.recruit(net,z,torch.zeros(1,20),torch.tensor([[False,True,False,False]]),None,seen.append)
        self.assertEqual(seen[0].tolist(),[0,1,0])

    def test_freeze_and_golem(self):
        names=[waves.GOLEM,waves.HASTE,'Frost','Lightning','Graveyard']
        cost=np.array([160,3,3,1,2])
        for n in [6,7]:
            legal=np.array([False,True,True,True,True])
            waves.route_mask(legal,names,[1,0,0,0,0],cost,n,0,1,False,'freeze')
            self.assertEqual(legal.tolist(),[False,True,True,n==7,False])
        for carry in [False,True]:
            legal=np.ones(5,bool)
            waves.route_mask(legal,names,[0]*5,cost,250,1,0,carry)
            self.assertEqual(legal.tolist()[:2],[True,not carry])
        self.assertFalse(waves.valid_route([[],[waves.GOLEM]]))
        self.assertTrue(waves.valid_route([[waves.HASTE],[waves.GOLEM]]))
        self.assertTrue(waves.valid_route([['Mega Sparky','Rage'],['Mega Sparky','Frost']]))

    def test_schedule21(self):
        from rl import cliffs as c
        for delta,n in [(0,40),(14999,40),(15000,35),(24999,35),(25000,30)]:
            for d,p in c.plan(delta).items():
                self.assertEqual(sum(p.values()),n)
                self.assertEqual(d=='dragon_cliffs',bool(set(c.STYLES)&set(p)))
                self.assertIn('freeze',p)

    def test_cliff_roster(self):
        from rl import cliffs as c
        import json
        from pathlib import Path
        cfg=json.loads((Path(__file__).resolve().parents[2]/'config/capital_army.json').read_text())
        costs={k:v['spaces'] for k,v in cfg['units'].items()}|cfg['spells']
        names=sorted(costs)
        air=np.array([k in train.raid.AIR for k in names])
        spell=np.array([k in cfg['spells'] for k in names])
        cost=np.array([costs[k] for k in names])
        rng=np.random.default_rng(2121)
        for style in c.STYLES:
            for mode,cap in train.CAP.items():
                for seed in range(24):
                    phase=seed%2
                    carried=style=='dc_golem' or seed%4==3
                    counts=np.zeros(len(names),int)
                    cards=[]
                    for kind,left in enumerate([250,7]):
                        while left:
                            legal=(spell==bool(kind)) & (cost<=left)
                            train.limits(legal,counts,names.index('Super Miner'),mode)
                            waves.route_mask(legal,names,counts,cost,left,phase,kind,carried)
                            free=legal.copy()
                            c.mask(style,seed,names,cost,counts,legal,left,kind,phase,air)
                            self.assertTrue(legal.any(),(style,seed,left,cards))
                            self.assertFalse((legal & ~free).any())
                            j=rng.choice(np.flatnonzero(legal))
                            counts[j]+=1
                            left-=cost[j]
                            cards.append(names[j])
                    self.assertTrue(c.met(style,seed,cards,train.raid.AIR,costs))
                    if style=='dc_wizard':self.assertNotIn(c.HASTE,cards)
                    if cap is not None:self.assertLessEqual(cards.count('Super Miner'),cap)

    def test_late_haste(self):
        h,g=waves.HASTE,waves.GOLEM
        self.assertTrue(waves.valid_route([[],[g,h]]))
        self.assertTrue(waves.valid_route([[],['Mega Sparky',h]]))
        self.assertFalse(waves.valid_route([[h],[g,h]]))
        self.assertFalse(waves.valid_route([[g],[h]]))
        names=[g,h,'Frost','Lightning','Graveyard']
        cost=np.array([160,3,3,1,2])
        for carry in [True,False]:
            mask=np.array([0,1,1,1,1],bool)
            waves.route_mask(mask,names,[1,0,0,0,0],cost,3,1,1,carry)
            self.assertEqual(mask.tolist(),[False,False,True,True,True] if carry else [False,True,False,False,False])

    def test_focus(self):
        from rl import focus,cliffs
        from pathlib import Path
        import tempfile,json
        rows=[list(r) for r in zip(*cliffs.WEIGHTS)]+[list(r) for r in zip(*cliffs.CLIFFS)]
        def parse(source):return focus.read_saved(json.dumps(dict(cells=[dict(source=source)])))
        self.assertEqual(parse('FOCUS='+repr(rows)),rows)
        with self.assertRaises(ValueError):parse('FOCUS=print(123)')
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'focus.json'
            focus.publish(p,rows)
            for n in [0,15000,25000]:self.assertEqual(cliffs.current(n,p),cliffs.plan(n))
            rows[0][1]=30
            focus.publish(p,rows)
            rows[0][1]=99
            with self.assertRaises(ValueError):focus.publish(p,rows)
            self.assertEqual(cliffs.current(16000,p)['*']['golem_haste'],30)
