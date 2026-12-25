import unittest
from unittest.mock import patch
import numpy as np
import torch
from rl import train, waves as w
from rl.transfer import Transfer


class TestR18(unittest.TestCase):
    def test_routes(self):
        for style in w.STYLES - {'haste'}:
            self.assertEqual(w.constraint(style, 0, False, 2), style)
            self.assertIsNone(w.constraint(style, 0, False, 3))
            self.assertIsNone(w.constraint(style, 1, True, 3))
            self.assertEqual(w.constraint(style, 1, False, 3), style)
        for seed in (2, 3):
            self.assertEqual(w.constraint('haste', 0, False, seed), 'haste')
            self.assertIsNone(w.constraint('haste', 1, False, seed))

    def test_armies(self):
        air = {'a','b'}
        costs = {'a':40,'b':20}
        self.assertTrue(w.matches('air',['a','b','ground'],costs,air,100))
        self.assertFalse(w.matches('air',['a','ground'],costs,air,100))
        self.assertTrue(w.matches('nopekka',['a'],costs,air,100))
        self.assertFalse(w.matches('nopekka',[w.PEKKA],costs,air,100))
        for style,(card,n) in w.TASKS.items():
            self.assertTrue(w.matches(style,[card]*n,costs,air,100))
            self.assertFalse(w.matches(style,[card]*(n-1),costs,air,100))

    def test_masks(self):
        names=[w.PEKKA,'a','b','Mountain Golem',w.HASTE,'Frost']
        for task,kind,spent,expected in [('air',0,0,[1,2]),('air',0,60,[0,1,2,3]),
                ('golem',0,0,[3]),('golem',1,0,[4,5]),('nopekka',0,0,[1,2,3]),
                ('haste',1,0,[4]),('freeze',1,0,[5]),(None,0,0,[0,1,2,3])]:
            mask=(np.arange(6)>=4)==bool(kind)
            w.restrict(mask,task,names,np.array([0,spent//10,0,0,0,0]),names[4:],kind,np.array([0,1,1,0,0,0],bool),np.array([40,10,15,60,3,3]),3 if kind else 60,100)
            self.assertEqual(np.flatnonzero(mask).tolist(),expected)

    def test_replay(self):
        m=Transfer()
        record=dict(verified=True,source='human',default=False,score=[3,100],style='golem',taskWaves=[2])
        rows=[(0,[i,0,0,0,1],[True,False],0,0,[True,True]) for i in (0,1)]
        for bad in [dict(verified=False),dict(default=True),dict(rejected=1),dict(source='mutation'),
                    dict(score=[2,99]),dict(taskWaves=[])]:
            m.add((),record|bad,rows)
        self.assertIsNone(m.take())
        m.add((),record|dict(style='policy'),rows)
        m.add((),record,rows)
        demo=m.take()
        self.assertEqual(demo.focus,[False,True])
        self.assertEqual(demo[1][2],[True,True])
        self.assertFalse(any(m.take().focus))
        while m.take():pass
        self.assertEqual(m.styles,{'policy':4,'golem':8})

    def test_gradient(self):
        torch.set_num_threads(1)
        net=train.Policy(3)
        opt=torch.optim.Adam(net.parameters())
        sp=torch.tensor([True,False,False])
        x=np.zeros((train.CHANNELS,50,50),np.float16)
        rows=[]
        for phase in (0,1):
            f=np.zeros(20,np.float32)
            f[-5],f[-1]=phase,1
            rows.append((x,f,np.array([0,1,0,0],bool),np.array([1,0,0,0,0,0]),0.,np.array([0,1,1,0],bool)))
        m=Transfer()
        m.add((),dict(verified=True,source='human',default=False,score=[3,100],style='air',taskWaves=[2]),rows)
        with patch.object(train,'TRANSFER',True),patch.object(train.perf,'FAST',True),patch.object(train.perf,'EPOCHS',2):
            stats=train.learn(net,opt,[((3,100,0),rows,0),((2,90,0),rows,0)],sp,[],rehearse=m.take())
        self.assertTrue(np.isfinite(stats['loss']))
        self.assertGreater(net.head.bias.grad[:3].abs().sum().item(),0)

    def test_full_roster(self):
        import json
        from pathlib import Path
        cfg=json.loads((Path(__file__).resolve().parents[2]/'config/capital_army.json').read_text())
        costs={k:v['spaces'] for k,v in cfg['units'].items()}|cfg['spells']
        names=sorted(costs)
        air=np.array([k in train.raid.AIR for k in names])
        spell=np.array([k in cfg['spells'] for k in names])
        cost=np.array([costs[k] for k in names])
        rng=np.random.default_rng(18)
        for style in sorted(w.STYLES|{'policy'}):
            for mode,cap in train.CAP.items():
                for seed in range(12):
                    met=False
                    for phase in (0,1):
                        task=w.constraint(style,phase,met,seed)
                        counts=np.zeros(len(names),int)
                        cards=[]
                        for kind,left in enumerate([cfg['troop_spaces'],cfg['spell_spaces']]):
                            while left:
                                legal=(spell==bool(kind)) & (cost<=left)
                                train.limits(legal,counts,names.index('Super Miner'),mode)
                                if phase:legal[names.index(w.HASTE)]=False
                                free=legal.copy()
                                w.restrict(legal,task,names,counts,cfg['spells'],kind,air,cost,left,cfg['troop_spaces'])
                                self.assertFalse((legal & ~free).any())
                                c=rng.choice(np.flatnonzero(legal))
                                counts[c]+=1
                                left-=cost[c]
                                cards.append(names[c])
                        if phase:self.assertNotIn(w.HASTE,cards)
                        if cap is not None:self.assertLessEqual(cards.count('Super Miner'),cap)
                        met=met or w.matches(style,cards,costs,train.raid.AIR,cfg['troop_spaces'])
                    self.assertEqual(met,style!='policy')
