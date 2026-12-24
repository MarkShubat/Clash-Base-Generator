import copy
import unittest
import torch
from rl import perf
from rl.train import Policy


class FastPaths(unittest.TestCase):
    def test_gradients(self):
        torch.set_num_threads(1)
        torch.manual_seed(123)
        ref=Policy(5)
        fast=copy.deepcopy(ref)
        opts=[torch.optim.Adam(n.parameters(),lr=.00015) for n in (ref,fast)]
        x=torch.rand(5,27,50,50)
        ids=torch.tensor([0,0,1,2,3,3,4])
        pad=torch.tensor([0,1,2,3,4,5,6,6])
        f=torch.randn(7,22)
        f[:,-1]=torch.tensor([1,1,0,0,1,1,0])
        mask=torch.ones(7,6,dtype=torch.bool)
        mask[:,-1]=f[:,-1]==0
        sp=torch.tensor([False]*4+[True])
        a=torch.zeros(7,6,dtype=torch.long)
        a[:,0]=torch.arange(7)%5
        a[3,5]=1
        for aux in (False,True):
            _,p,v,_,e=ref(x[ids][pad],f[pad],mask[pad],sp,actions=a[pad],batch=2)
            q,w,h=perf.compact(fast,x,f,mask,sp,a,[4,3],ids,aux)
            torch.testing.assert_close(v[:7],w)
            losses=[v[:7,1:].square().mean(),w[:,1:].square().mean()]
            if not aux:
                torch.testing.assert_close(p[:7],q)
                torch.testing.assert_close(e[:7],h)
                losses[0]+=p[:7].mean()+e[:7].mean()
                losses[1]+=q.mean()+h.mean()
            for opt,loss in zip(opts,losses):
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
            for l,r in zip(ref.parameters(),fast.parameters()):
                torch.testing.assert_close(l.grad,r.grad,atol=2e-6,rtol=2e-4)
                torch.testing.assert_close(l,r,atol=1e-5,rtol=1e-4)

    def test_recruit(self):
        net=Policy(5)
        x=torch.rand(1,27,50,50)
        f=torch.rand(1,22)
        mask=torch.tensor([[True]*5+[False]])
        a,p,h=perf.recruit(net,perf.encode(net,x)[1],f,mask,None)
        _,q,_,k,_=net(x,f,mask,torch.zeros(5,dtype=torch.bool),actions=a)
        torch.testing.assert_close(p,q)
        torch.testing.assert_close(h,k)

    def test_incremental_terrain(self):
        from types import SimpleNamespace as NS
        import numpy as np
        from rl.train import terrain_image
        palette={k:dict(w=2,h=2,group=k,hidden=k=='secret')
                 for k in ['hall','wall','trap','secret','tower']}
        board=dict(items=[dict(key=k,x=i*3,y=1) for i,k in enumerate(palette)])
        cells={(0,0)}
        b=NS(engine=NS(cat={'modes':{'capital':palette}}),request=dict(board=board),
             reachable=lambda:cells,hp=dict.fromkeys(range(5),100))
        before=perf.terrain(b)
        for hp in [50,0,10]:
            if hp:b.hp[0]=hp
            else:
                del b.hp[0]
                cells={(0,0),(0,1)}
            np.testing.assert_array_equal(perf.terrain(b),terrain_image(b))
        self.assertEqual(before[2,1,0],1)
        self.assertEqual(before[0,1,0],0)

    def test_probe_isolation(self):
        import tempfile,os
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,R15_PROBE_BATCHES='8'):
            p=Path(tmp)/'R15_bench'
            p.mkdir()
            with self.assertRaises(ValueError):perf.probe_batches(p,['a'])
            (p/'latest.pt').touch()
            self.assertEqual(perf.probe_batches(p,['a','b']),8)
            with self.assertRaises(ValueError):perf.probe_batches(p,['a','b','c'])
            with self.assertRaises(ValueError):perf.probe_batches(p.parent,['a'])

    def test_drift_by_epoch(self):
        from rl.train import learn
        from unittest.mock import patch
        import numpy as np
        torch.set_num_threads(1)
        torch.manual_seed(12)
        model=Policy(3)
        spell=torch.zeros(3,dtype=torch.bool)
        x=torch.ones(2,27,50,50)
        f=torch.zeros(2,20)
        f[0,-1]=1
        legal=torch.ones(2,4,dtype=torch.bool)
        legal[0,-1]=False
        with torch.no_grad():
            actions,lp,*_=model(x,f,legal,spell,batch=1)
        rows=[(x[i].numpy().astype(np.float16),f[i].numpy(),legal[i].numpy(),
               actions[i].numpy(),lp[i].item()) for i in range(2)]
        data=[((2,i,0),rows,0) for i in range(4)]
        for epochs in (2,3):
            net=copy.deepcopy(model)
            opt=torch.optim.Adam(net.parameters(),lr=.00015)
            with patch.object(perf,'FAST',True),patch.object(perf,'EPOCHS',epochs):
                r=learn(net,opt,data,spell,[])
            for stage in ('Army','Battle'):
                self.assertLess(abs(r['kl'+stage+'1']),1e-5)
                self.assertEqual(r['clip'+stage+'1'],0)
                self.assertIn('kl'+stage+str(epochs),r)
                self.assertNotIn('kl'+stage+str(epochs+1),r)
            self.assertEqual(int(opt.state[net.head.weight]['step']),epochs)

    def test_transient_shot_and_last_motion(self):
        from rl.reactive import Observer
        from types import SimpleNamespace
        from collections import Counter
        b=SimpleNamespace(margin=0,hp={},spent=set(),tick=1,
            engine=SimpleNamespace(cat={'modes':{'capital':{}}}),
            request={'board':{'items':[]}},snapshot=dict(actorFrame=[0,[]],actorVisualFrame=[0,[]]))
        o=Observer(None,Counter())
        o.start(b)
        b.snapshot['projectileFrames']=[(1,[[5,0,0,0]]),(2,[])]
        o.sample(b)
        self.assertEqual(o.events,{'shot'})
        self.assertEqual(o.shots,{})
        b.snapshot['projectileFrames']=[(3,[[5,0,0,0]]),(4,[[5,0,512,1024]])]
        o.sample(b)
        self.assertEqual(o.motion,{5:(2,1)})

    def test_terminal_gae(self):
        from rl.lab import advantages
        self.assertEqual(advantages([.125,.25],.5,1),[.375,.25])
        self.assertEqual(advantages([.125,.25],.5,0),[.125,.25])
        self.assertEqual(advantages([.125,.25],.5,.5),[.25,.25])

    def test_replay_filter_and_frontier(self):
        from rl.lab import Memory,frontier
        bank=Memory()
        r=dict(style='policy',score=[3,100,0],verified=False)
        bank.add(1,r,[1])
        self.assertIsNone(bank.take())
        r['verified']=True
        bank.add(1,r,[1])
        bank.add(1,r,[1,2])
        self.assertEqual(bank.take(),[1])
        for i in range(50):bank.add(i,r,[0]*110)
        self.assertLessEqual(sum(map(len,bank.rows.values())),1200)
        history={'a/m/policy':[1]*10,'b/m/policy':[0]*7+[1]*3,'excluded/m/policy':[1]*9}
        self.assertEqual(frontier(['a','b'],'a',history,'m',0),'b')
        self.assertEqual(frontier(['a','b'],'a',history,'m',1),'a')
        self.assertEqual(frontier(['a','b'],'a',{},'m',0),'a')

    def test_gae_rehearsal(self):
        from rl import lab
        from rl.train import learn
        import numpy as np
        from unittest.mock import patch
        torch.set_num_threads(1)
        torch.manual_seed(42)
        net=Policy(3)
        sp=torch.zeros(3,dtype=torch.bool)
        x=torch.ones(4,27,50,50)
        f=torch.zeros(4,20)
        f[::2,-1]=1
        f[2:,-5]=1
        legal=torch.ones(4,4,dtype=torch.bool)
        legal[:,-1]=False
        with torch.no_grad():
            a,p,v,*_=net(x,f,legal,sp)
        rows=[(x[i].numpy().astype(np.float16),f[i].numpy(),legal[i].numpy(),a[i].numpy(),
               p[i].item(),v[i,0].item()) for i in range(4)]
        data=[((2,i,0),rows,0) for i in range(4)]
        with patch.object(lab,'LEARN',True),patch.object(perf,'FAST',True),patch.object(perf,'EPOCHS',2):
            ref=copy.deepcopy(net)
            for model,old in ((net,rows),(ref,None)):
                opt=torch.optim.Adam(model.parameters(),lr=.00015)
                diag=learn(model,opt,data,sp,[],rehearse=old)
                self.assertTrue(np.isfinite(list(diag.values())).all())
                self.assertEqual(int(opt.state[model.head.weight]['step']),2)
            self.assertFalse(torch.equal(net.head.weight,ref.head.weight))

    def test_production_two_pass_requires_explicit_resume(self):
        from unittest.mock import patch
        from pathlib import Path
        import os,tempfile
        with tempfile.TemporaryDirectory() as tmp, patch.object(perf,'EPOCHS',2), patch.dict(os.environ, R15_PROBE_BATCHES='0',R15_STABLE='1'):
            path=Path(tmp)/'R15_multi_v1'
            path.mkdir()
            with self.assertRaises(ValueError):perf.probe_batches(path,['a'])
            (path/'latest.pt').touch()
            self.assertEqual(perf.probe_batches(path,['a']),0)
            for key,value in [('R15_STABLE','0'),('R15_PROBE_BATCHES','8')]:
                with patch.dict(os.environ,{key:value}):
                    with self.assertRaises(ValueError):perf.probe_batches(path,['a'])
