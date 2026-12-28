import unittest
from collections import Counter
from types import SimpleNamespace as NS
import numpy as np
import torch
from rl import panel26, raid22, timing
from rl.reactive import CHANNELS, Observer
from rl.train import Policy,restore
from test_r8 import scene


class Timing(unittest.TestCase):
    def test_whole_clock(self):
        b=scene()
        b.sent=[]
        stats=Counter()
        while timing.wait_allowed(b,2):
            timing.advance(b,timing.wait_until(b,2,665),stats,hold=True)
        self.assertEqual(b.tick,b.end-2)
        self.assertFalse(timing.wait_allowed(b,2))
        self.assertTrue(timing.wait_allowed(b,1))
        self.assertEqual(stats['interrupts'],0)

    def test_spam_and_priority(self):
        b=scene()
        stats=Counter()
        def step(t,borrow):
            b.tick=t
            b.observer.events.update(('shot','split','spawn','loss'))
            if t==37:b.observer.events.add('zone')
            if t==61:b.observer.events.add('dragon')
        b.step=step
        self.assertEqual(timing.advance(b,301,stats),'zone')
        self.assertEqual(b.tick,37)
        self.assertEqual(timing.advance(b,301,stats,hold=True),'dragon')
        self.assertEqual(b.tick,61)
        timing.advance(b,301,stats)
        self.assertEqual(b.tick,301)
        self.assertEqual(stats['wake/hold/dragon'],1)
        self.assertEqual(stats['interrupts'],2)

    def test_critical_damage_and_death(self):
        b=scene()
        b.observer.registry={42:'capital:Mega Sparky'}
        b.snapshot['actorFrame'][1][0][4]=28
        stats=Counter()
        self.assertEqual(timing.advance(b,900,stats,True),'coreHit')
        x=np.zeros((CHANNELS,50,50))
        b.observer.draw(x)
        self.assertEqual(x[27,4,4],1)
        self.assertGreater(x[30,2,2],0)
        b.snapshot['actorFrame'][1].pop(0)
        self.assertEqual(timing.advance(b,900,stats,True),'coreLoss')
        b.observer.draw(x)
        self.assertEqual(x[28,4,4],1)

    def test_zone_and_tesla(self):
        b=scene()
        zone={(1,1)}
        b.reachable=lambda:zone
        b.observer.start(b)
        b._jumps=((8,9,1),)
        zone.add((3,2))
        self.assertEqual(timing.advance(b,500,Counter()),'zone')
        x=np.zeros((CHANNELS,50,50))
        x[0,1,1]=x[0,2,3]=1
        b.observer.draw(x)
        self.assertEqual(x[29].sum(),1)
        self.assertEqual(x[29,2,3],1)
        b.revealed={1}
        b.hp[1]=100
        self.assertEqual(timing.advance(b,500,Counter(),True),'tesla')

    def test_timing_record(self):
        sent=[(0,NS(card='Super PEKKA')),(1875,NS(card='A')),(10000,NS(card='Frost'))]
        r=timing.wave_stats(sent,{'Frost'},Counter(waitTicks=34),Counter(waitTicks=12))
        self.assertEqual(r['by30'],{'0':1,'30':1})
        self.assertEqual(r['counters'],{'waitTicks':22})
        self.assertEqual(r['spells'],[['Frost',160.0]])


class Import(unittest.TestCase):
    def test_adam_and_old_inputs(self):
        legacy=Policy(3)
        legacy.cues=torch.nn.Conv2d(13,32,4,2,1,bias=False)
        opt=torch.optim.Adam(legacy.parameters())
        sum(p.sum() for p in legacy.parameters()).backward()
        opt.step()
        net=Policy(3)
        new=restore(net,dict(model=legacy.state_dict(),opt=opt.state_dict()))
        x=torch.rand(1,CHANNELS,50,50)
        torch.testing.assert_close(net.cues(x[:,14:]),legacy.cues(x[:,14:27]))
        for name in ('exp_avg','exp_avg_sq'):
            v=new.state[net.cues.weight][name]
            torch.testing.assert_close(v[:,:13],opt.state[legacy.cues.weight][name])
            self.assertEqual(v[:,13:].abs().sum(),0)
        net.cues(x[:,14:]).sum().backward()
        new.step()
        self.assertGreater(net.cues.weight[:,13:].abs().sum(),0)

    def test_rename(self):
        st=dict(panel=[],panel21=[],catalog={},validation={})
        for j,kind in enumerate(['default','other','tournament','validation','extra','extra']):
            bid=str(j)
            st['validation' if j==3 else 'catalog'][bid]=dict(name='renamed'+bid,default=j==0)
            st['panel21' if j>=4 else 'panel'].append(dict(at=1,board=bid,kind=kind,
                seeds={m:100*j+i for i,m in enumerate(raid22.MODES)}))
        panel26.restore_plan(st,1)
        def assess(board,mode,seeds):
            return dict(clears=int(board==st['validation']['3']),stars=1,pct=50)
        panel26.evaluate(st,st['catalog'],st['validation'],2,2,assess)
        baseline=raid22.panel({'d':st},['d'],2)
        self.assertEqual(baseline['rank'],[0,800.])
        st['catalog']['5']['name']='x'
        panel26.evaluate(st,st['catalog'],st['validation'],3,2,assess)
        control=raid22.panel({'d':st},['d'],3)
        self.assertEqual(panel26.select_best(baseline,control,baseline),baseline)
        control['rank']=[1,10.]
        self.assertEqual(panel26.select_best(baseline,control,baseline),control)
        with self.assertRaises(ValueError):
            panel26.select_best(baseline,dict(control,identity='wrong'),baseline)
        del st['catalog']['5']
        with self.assertRaises(ValueError):panel26.restore_plan(st,1)


class Distribution(unittest.TestCase):
    def test_spacing_is_conditional_and_entire_range_trainable(self):
        ticks=torch.zeros(2,665,requires_grad=True)
        logits=timing.duration_logits(ticks,torch.tensor([0,1]))
        prob=logits.softmax(-1)
        self.assertTrue(torch.all(prob>0))
        self.assertGreater(prob[1,100:].sum(),prob[0,100:].sum())
        (-torch.log(prob[:,-1])).sum().backward()
        self.assertTrue((ticks.grad[:,-1]<0).all())

    def test_protect_support(self):
        b=scene()
        b.snapshot['actorFrame'][1].append([3,44,2048,2048,30,30])
        b.snapshot['actorVisualFrame'][1].append([3,0,1,-1,-1,0,0])
        b.observer.start(b)
        b.observer.registry={42:'capital:Mega Sparky'}
        b.snapshot['actorFrame'][1].pop()
        self.assertEqual(timing.advance(b,500,Counter(),True),'screenLoss')
        self.assertEqual(b.tick,13)

    def test_held_pause_filters_routine_events(self):
        b=scene()
        stats=Counter()
        def step(t,borrow):
            b.tick=t
            b.observer.events.update(('shot','split','loss','zone','beam','burst'))
        b.step=step
        timing.advance(b,500,stats,True)
        self.assertEqual(b.tick,500)
        self.assertEqual(stats['holdCompleted'],1)
        self.assertGreater(stats['filteredPolls'],0)
