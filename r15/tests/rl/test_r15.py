import unittest
import torch
from rl.train import Policy, reset_return_head, MODES, CAP
from rl.objective import quality, panel_rank, prepare_district, reward, monitor
from rl.dashboard import snapshot

class TestObjective(unittest.TestCase):
    def test_returns(self):
        self.assertEqual([reward(x) for x in [(3,100,0),(3,100,800),(2,99,999),(1,89,80),(0,10,0)]],[1,1,0,0,0])
        self.assertEqual(set(MODES),set(CAP))

    def test_block_six(self):
        def rank(c,s,p,h):
            return quality(dict(tries=10,clears=c,total=[s,p,h]))
        self.assertGreater(rank(4,18,650,0),rank(0,20,990,1000))
        self.assertGreater(rank(4,19,650,0),rank(4,18,990,1000))
        self.assertGreater(rank(4,19,651,0),rank(4,19,650,1000))
        self.assertGreater(rank(4,19,651,1),rank(4,19,651,0))
        self.assertGreater(rank(10,30,1000,1),rank(10,30,1000,0))
        a=dict(n=4,clears=1,starSum=6,pctSum=250,hpSum=0)
        self.assertGreater(panel_rank({'open':a}), panel_rank({'open':dict(a,clears=0,starSum=8)}))

    def test_import_resume(self):
        d=dict(batches=20,elites={'open':{'old':{}}},pairs=[1],diagnostics=[1],panel=[1],
               lifetime={'old':[]},replays={'obsolete':{}},pins={'default':'base'},r13Human='a')
        prepare_district(d,20000)
        self.assertFalse({'lifetime','panel','diagnostics','replays'} & d.keys())
        self.assertEqual((d['elites'],d['r15Human'],d['batches']),({'open':{}},'a',20))
        d['pairs'].append(1)
        prepare_district(d,20200)
        self.assertEqual((d['pairs'],d['r15Start']),([1],20000))

    def test_head(self):
        net=Policy(3)
        opt=torch.optim.Adam(net.parameters())
        net.head.weight.sum().backward()
        opt.step()
        before=net.head.weight.detach().clone()
        reset_return_head(net,opt)
        before[-4].zero_()
        self.assertTrue(torch.equal(before,net.head.weight))
        self.assertFalse(opt.state[net.head.weight]['exp_avg'][-4].any())
        self.assertTrue(opt.state[net.head.weight]['exp_avg'][-3].any())

    def test_live(self):
        r=dict(mode='cap5',source='human',default=False,style='policy',reward=1,score=[3,100,10],
               events=dict(haste='0',sparky='0',freeze='0'))
        rows=[r,dict(r,default=True),dict(r,style='air'),dict(r,source='champion'),
              dict(r,reward=0,score=[2,80,20])]
        live=snapshot({'q':dict(pairs=rows)},['q'],20016,20000,False,0,0)
        self.assertEqual(live['r15Episodes'],16)
        self.assertEqual(live['custom']['policy']['cap5']['rate'],.5)
        self.assertEqual(live['custom']['special']['all']['n'],1)
        self.assertIsNone(monitor([])['policy']['all']['rate'])

    def test_matched(self):
        from rl.objective import comparison
        def row(at,seed,c):
            return dict(at=at,seeds={'cap5':seed},kind='validation',board='base',
                        results={'cap5':dict(clears=c)})
        st={'q':dict(panel=[row(16,1,0),row(32,2,1)])}
        self.assertEqual(comparison(st,['q'],16),[])
        st['q']['panel'][-1]=row(32,1,1)
        self.assertEqual(comparison(st,['q'],16)[0]['gained'],1)

    def test_ppo_terminal_and_resume(self):
        from collections import deque
        import io
        from rl.train import learn, restore, CHANNELS
        torch.set_num_threads(1)
        torch.manual_seed(14)
        net=Policy(3)
        opt=torch.optim.Adam(net.parameters())
        sp=torch.tensor([True,False,False])
        x=torch.ones(2,CHANNELS,50,50)
        f=torch.zeros(2,11)
        mask=torch.ones(2,4,dtype=torch.bool)
        with torch.no_grad():
            actions,lp,*_=net(x,f,mask,sp)
            rows=[(x[i].numpy(),f[i].numpy(),mask[i].numpy(),actions[i].numpy(),lp[i].item()) for i in range(2)]
        batch=[(s,rows,0) for s in [(3,100,0),(3,100,50),(2,99,10),(1,40,0)]]
        memory=deque()
        learn(net,opt,batch,sp,memory)
        self.assertEqual(sorted(r for _,r,_ in memory),[-.25,0,0,.25])
        buf=io.BytesIO()
        torch.save(dict(model=net.state_dict(),opt=opt.state_dict()),buf)
        buf.seek(0)
        resumed=Policy(3)
        opt2=restore(resumed,torch.load(buf,weights_only=True,map_location='cpu'))
        self.assertTrue(torch.equal(net.head.weight,resumed.head.weight))
        stats=learn(resumed,opt2,batch,sp,memory)
        self.assertTrue(torch.isfinite(torch.tensor(list(stats.values()))).all())

    def test_pairing(self):
        from rl.objective import paired
        a,b,c=(3,100,0),(2,51,0),(1,99,100)
        self.assertEqual(paired([a,b,c,a,b,c,a,a],[0,.25,.25,.25]),[.5,-.5,-.5,.5,.25,-.25,0,0])
        self.assertEqual(paired([c,b],[.125]),[-.125,.125])
        self.assertEqual(paired([b,c],[0]),[0,0])
        self.assertEqual(paired([b,(2,51,90)],[0]),[0,0])
        with self.assertRaises(ValueError):paired([a],[])

    def test_gate(self):
        from rl.objective import health
        d=dict(diagnostics=[dict(at=i,n=16,positives=0,unitH=2) for i in range(16)])
        self.assertTrue(health({'d':d},['d'])['alert'])
        d['diagnostics'][-1]['positives']=1
        self.assertFalse(health({'d':d},['d'])['alert'])

    def test_three_of_two_hundred(self):
        from rl.objective import failure_weight, paired
        w=failure_weight([1]*3+[0]*197)
        self.assertAlmostEqual(w,.225625)
        scores=[(2,90,0),(2,75,99),(3,100,0),(2,99,0)]
        values=paired(scores,[w,w])
        self.assertAlmostEqual(values[0],.225625)
        self.assertAlmostEqual(values[1],-.225625)
        self.assertEqual(values[2:],[.5,-.5])

    def test_recovery_and_small_samples(self):
        from rl.objective import failure_weight
        self.assertEqual(failure_weight([]),.25)
        self.assertAlmostEqual(failure_weight([1]),.25*(1-1/32/.3)**2)
        self.assertEqual(failure_weight([1]*60+[0]*140),0.)
        self.assertEqual(failure_weight([1]*60+[0]*200),.25)

    def test_saved_window(self):
        import io
        from rl.objective import prior_window, record_result
        d={}
        row=dict(source='human',board='x',mode='cap5',style='policy',score=[3,100,0])
        for i in range(201):
            record_result(d,dict(row,verified=i<4))
        record_result(d,dict(row,verified=True,source='mutation'))
        buf=io.BytesIO()
        torch.save(dict(districts={'q':d}),buf)
        buf.seek(0)
        restored=torch.load(buf,weights_only=True)['districts']['q']
        n,wins,w=prior_window(restored,'x','cap5','policy')
        self.assertEqual((n,wins),(200,3))
        self.assertAlmostEqual(w,.225625)
        for key in [('y','cap5','policy'),('x','open','policy'),('x','cap5','air')]:
            self.assertEqual(prior_window(restored,*key),(0,0,.25))
        for _ in range(3):
            record_result(restored,dict(row,score=[2,98,0],verified=None))
        self.assertEqual(prior_window(restored,'x','cap5','policy'),(200,0,.25))
