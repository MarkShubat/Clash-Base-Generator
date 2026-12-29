import unittest
from rl import seeds27


class Seeds(unittest.TestCase):
    def test_pairs(self):
        for i in range(0, 2048, 2):
            a, b = (seeds27.raid_seed(j, True) for j in (i, i+1))
            self.assertEqual(a, b)
            self.assertEqual(seeds27.raid_seed(i, False), i)
            self.assertNotEqual(seeds27.derive(i, "policy"), seeds27.derive(i+1, "policy"))
            self.assertEqual(len(set(seeds27.read(seeds27.fields(a)))), 2)

    def test_legacy(self):
        self.assertEqual(seeds27.read(dict(seed=0)), [0, 0])
        for bad in (dict(seed=1, waveSeeds=[1, 1]), dict(seed=1, seedSchema=2),
                    dict(seed=True), dict(seed=1, seedSchema=2, waveSeeds=[3, 4])):
            with self.assertRaises(ValueError):
                seeds27.read(bad)


class Clock(unittest.TestCase):
    def test_capacity(self):
        from types import SimpleNamespace as NS
        from rl import timing
        out = timing.capacity([(0, NS(card="a")), (17, NS(card="s"))],
                              {"a":160,"b":90,"s":3}, {"s":3}, {"b":1})
        self.assertEqual(out["troops"], dict(total=250, left=90, quartileTicks=[0,0,None,None]))
        self.assertEqual(out["spellCapacity"]["quartileTicks"], [17]*4)
        self.assertEqual(out["lastCommandTick"], 17)

    def test_bins(self):
        from rl import timing
        for hold in (True,False):
            for i in range(665):
                self.assertEqual(i, timing.bin_for(timing.duration(i, hold), hold))
        self.assertEqual(timing.duration(0, False), 0)
        self.assertEqual(timing.duration(0, True), 1)
        if timing.MODERN:
            self.assertGreater(timing.duration(664, True), 2600)

    def test_same_probability(self):
        import torch
        from rl import perf, train
        net = train.Policy(3)
        x = torch.randn(8, train.CHANNELS, 50, 50)
        x[:, 0] = x[:, 0] > 0
        f = torch.rand(8, 20)
        f[:, -1] = 0
        legal = torch.ones(8, 4, dtype=torch.bool)
        legal[0, -1] = False
        spell = torch.tensor([False,True,False])
        a, lp, *_ = net(x,f,legal,spell,batch=2,quick=True,generator=torch.Generator().manual_seed(7))
        self.assertFalse(a[0,5])
        fast = perf.compact(net,x,f,legal,spell,a,[4,4],torch.arange(8),False)[0]
        torch.testing.assert_close(lp,fast,atol=2e-5,rtol=1e-5)
        a[1,5] = 1
        full = net(x,f,legal,spell,actions=a,batch=2)[1]
        fast = perf.compact(net,x,f,legal,spell,a,[4,4],torch.arange(8),False)[0]
        torch.testing.assert_close(full,fast,atol=2e-5,rtol=1e-5)


class Demonstrations(unittest.TestCase):
    def test_multiset_and_exclusions(self):
        import numpy as np
        from rl.imitate27 import targets, weight
        rows = [([], [1], [True,False,False], [c,0,0,0,0,0], 0, [True,True,False])
                for c in (0,1,1)]
        labels,legal = targets(rows,2)
        np.testing.assert_allclose(labels[0],[1/3,2/3])
        np.testing.assert_allclose(labels[1:],[ [0,1],[0,1] ])
        self.assertTrue(legal[0,1])
        self.assertEqual(weight(0,128),1)
        self.assertEqual(weight(96,128),0)
        self.assertEqual(weight(99999,128),0)
        rows[-1][5][1] = False
        with self.assertRaises(ValueError):
            targets(rows,2)

    def test_order_only(self):
        from types import SimpleNamespace as NS
        import numpy as np
        from rl.probe27 import Script, Unavailable
        from rl import timing
        script = Script(dict(seed=1,trace=[dict(commands=[[6,"a",1.,1.]])]),"F")
        script.wave(0)
        b = NS(sent=[],tick=45)
        legal = np.array([True,True])
        self.assertTrue(script.align(b))
        with self.assertRaises(Unavailable):
            script.mask(b,np.array([False,True]),["a","b"])
        self.assertEqual(script.mask(b,legal,["a","b"]).tolist(),[True,False])
        for pause in (0,1):
            a=[0,555,2,3,252,pause]
            self.assertEqual(script.action(b,None,None,a),a)
        b.sent.append((45,NS(card="a")))
        self.assertTrue(script.align(b))
        self.assertTrue(script.mask(b,legal,["a","b"]).all())
        w=dict(commands=[[45,"a",5.,5.],[65,"b",6.,6.]],timing26={})
        script.finish(w)
        self.assertEqual(w["timing26"]["freeTail"],1)
        cap=timing.capacity([(0,NS(card="Mountain Golem")),(1,NS(card="s"))],
                            {"Mountain Golem":160,"s":3,"b":10},{"s"},{"b":9})
        self.assertEqual(cap["coreReserve"],[["Mountain Golem",0,90]])

    def test_closed_cell(self):
        import numpy as np
        from types import SimpleNamespace
        from rl.probe27 import Script, Unavailable
        r = dict(seed=5, trace=[dict(commands=[[3,"card",1.,1.]])])
        script = Script(r,"D")
        script.wave(0)
        b = SimpleNamespace(sent=[], tick=1)
        with self.assertRaises(Unavailable):
            script.action(b,np.zeros((1,50,50)),[False],[0]*6)

    def test_validation_never_falls_back_to_training(self):
        from rl import demos27
        from pathlib import Path
        import json
        pools = json.loads((Path(demos27.__file__).with_name("hof.json")).read_text())
        _, held, docs = pools["golem_quarry"]
        with self.assertRaises(ValueError):
            demos27.identify(docs[next(iter(held))],pools)


class Release(unittest.TestCase):
    def test_legacy_telemetry_preserved(self):
        from collections import Counter
        from types import SimpleNamespace as NS
        from rl import timing
        sent = [(2, NS(card="s"))]
        t = timing.wave_stats(sent,{"s"},Counter(),Counter())
        t.update(timing.capacity(sent,{"s":2},{"s"},{}))
        self.assertEqual(t["spells"],[["s",.032]])
        self.assertEqual(t["spellCapacity"]["quartileTicks"],[2]*4)

    def test_native_checkpoint_restore(self):
        import torch
        from rl import train
        model = train.Policy(4)
        optimizer = torch.optim.Adam(model.parameters())
        sum(p.square().sum() for p in model.parameters()).backward()
        optimizer.step()
        other = train.Policy(4)
        restored = train.restore(other, {"model":model.state_dict(),"opt":optimizer.state_dict()})
        for p,q in zip(model.parameters(),other.parameters(),strict=True):
            self.assertTrue(torch.equal(p,q))
            for key in ("exp_avg","exp_avg_sq","step"):
                self.assertTrue(torch.equal(optimizer.state[p][key],restored.state[q][key]))

    def test_imitation_isolation(self):
        from rl.imitate27 import update
        self.assertEqual(update(None,None,None,None,96,128),{"weight":0.})


class Support(unittest.TestCase):
    def test_visible_support(self):
        from types import SimpleNamespace as NS
        from rl.support27 import features
        obs=NS(registry={1:"capital:Mountain Golem"},units={12:(0,1,None,.8),13:(1,1,None,1.)})
        b=NS(sent=[(1,NS(card="Mountain Golem"))],tick=626,observer=obs,inventory={"a":9,"s":1})
        v=features(b,{"Mountain Golem":160,"a":10,"s":7},{"s"})
        self.assertEqual(v,[.36,1.,.64,1.,1.,625/3750,.8,0.])
        del obs.units[12]
        b.tick+=1
        self.assertEqual(features(b,{"Mountain Golem":160,"a":10,"s":7},{"s"})[6],0.)

    def test_support_probabilities(self):
        from rl import train, timing, perf
        import torch
        if timing.VARIANT!="support":
            self.skipTest("support only")
        net=train.Policy(3)
        with torch.no_grad():
            net.support.weight.normal_(0,.01)
        x=torch.rand(4,31,50,50)
        x[:,0]=1
        f=torch.rand(4,28)
        f[:,-1]=0
        mask=torch.ones(4,4,dtype=torch.bool)
        sp=torch.tensor([False,True,False])
        a,lp,*_=net(x,f,mask,sp,quick=True)
        other=perf.compact(net,x,f,mask,sp,a,[4],torch.arange(4),False)[0]
        torch.testing.assert_close(lp,other,rtol=2e-5,atol=2e-5)
