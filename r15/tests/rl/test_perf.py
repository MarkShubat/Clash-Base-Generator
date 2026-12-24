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
