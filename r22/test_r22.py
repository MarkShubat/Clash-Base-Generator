"""Run against the built trainer with PYTHONPATH=trainer, CPU only."""
import unittest
from collections import Counter
import torch
from rl import raid22 as r, cliffs, train, perf
import numpy as np
from unittest.mock import patch


class Release(unittest.TestCase):
    def test_targets(self):
        self.assertEqual(r.targets([(3,100),(2,99),(3,100),(3,100)]),[.5,-.5,0,0])
        self.assertGreater(r.target((2,51),(1,95)),0)
        self.assertLess(r.target((2,81),(2,80)),r.target((2,90),(2,80)))
        self.assertEqual(r.target((2,71),(2,71)),0)
        self.assertLess(abs(r.target((2,99),(0,0))),.21)

    def test_schedule(self):
        for n,slug in [(6,'dragon_cliffs'),(7,'wizard_valley')]:
            catalog={str(i):dict(default=i==0) for i in range(n+1)}
            focus=cliffs.plan(0).get(slug,cliffs.plan(0)['*'])
            styles, caps = Counter(),Counter()
            for i in range(700):
                plan=r.schedule(slug,catalog,i,focus)
                self.assertEqual(len({x[0] for x in plan}),8)
                self.assertEqual([x[3] for x in plan if x[4]],['policy'])
                self.assertEqual(Counter(x[2] for x in plan),dict.fromkeys(r.MODES,2))
                styles.update(x[3] for x in plan)
                caps.update((x[0],x[2]) for x in plan[:6])
            self.assertEqual(styles['policy'],3360)
            self.assertEqual(len(set(caps.values())),1)
            for i in range(0,100,2):
                self.assertEqual(r.task_seed(i),r.task_seed(i+1))

    def test_continuation_ppo(self):
        torch.set_num_threads(1)
        net=train.Policy(3)
        opt=torch.optim.Adam(net.parameters())
        sp=torch.tensor([True,False,False])
        x=np.zeros((train.CHANNELS,50,50),np.float16)
        f=np.zeros(20,np.float32)
        f[-5],f[-1]=1,1
        mask=np.array([0,1,1,0],bool)
        h=torch.full((1,1,96),.7)
        with torch.no_grad():
            z=perf.encode(net,torch.as_tensor(x[None]).float())[1]
            a,lp,_=perf.recruit(net,z,torch.tensor(f[None]),torch.tensor(mask[None]),h)
        continuation=r.Continuation(h)
        continuation.append((x,f,mask,a[0].numpy(),lp.item(),mask))
        normal=list(continuation)
        normal[0]=(x,f,mask,a[0].numpy(),lp.item(),mask)
        with torch.no_grad():
            result=perf.compact(net,torch.as_tensor(x[None]).float(),torch.tensor(f[None]),
                torch.tensor(mask[None]),sp,a,[1],torch.tensor([0]),False,h)
            torch.testing.assert_close(result[0],lp,atol=1e-5,rtol=1e-5)
        records=[{},{}]
        with patch.object(perf,'FAST',True),patch.object(perf,'EPOCHS',2):
            train.learn(net,opt,[((2,85,0),continuation,0),((2,75,0),normal,0)],sp,[],records=records)
        self.assertEqual([p[0] for p in records[0]['ppo21']],[0,0,1,0])
        n,v,a=records[0]['ppo21'][2]
        self.assertAlmostEqual(v+a,r.target((2,85),(2,75)),places=5)

    def test_drop_stall(self):
        rows=['accepted','refused']
        self.assertEqual(r.reject_drop(rows,1,0,'unit'),1)
        self.assertEqual(rows,['accepted'])
        with self.assertRaises(r.DropStall):
            r.reject_drop(rows,1,63,'unit')
        fork={}
        calls=[]
        def play(job, shared):
            calls.append(job)
            if not shared:
                shared['prefix']=42
                raise r.DropStall('test')
            self.assertEqual(shared['prefix'],42)
            return (None,[],0,dict(reactions={}))
        result=r.retry_drop_stall(play,17,fork)
        self.assertEqual(calls,[17,17])
        self.assertEqual(result[3]['reactions']['dropRetries'],1)
        from unittest.mock import Mock
        fail=Mock(side_effect=r.DropStall('test'))
        with self.assertRaises(r.DropStall):
            r.retry_drop_stall(fail,17)
        self.assertEqual(fail.call_count,3)
        other=Mock(side_effect=RuntimeError('engine'))
        with self.assertRaisesRegex(RuntimeError,'engine'):
            r.retry_drop_stall(other,17)
        self.assertEqual(other.call_count,1)

    def test_best(self):
        def row(kind,score):
            return dict(kind=kind,at=0,board=kind,seeds={'cap5':50},
                        results={'cap5':dict(clears=int(score==100),stars=2,pct=score)})
        st=dict(catalog={'other':{'default':False}},panel=[row('validation',100),row('other',77)])
        self.assertEqual(r.panel({'d':st},['d'],0)['rank'],[0,1,77])


if __name__=='__main__':
    unittest.main()
