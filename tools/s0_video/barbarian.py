"""Vary only E2 command #4. Observe HP transitions and motion in engine coordinates."""
import json
import sys
import itertools
from concurrent.futures import ProcessPoolExecutor
import brute as m

def trial(job):
    seed,at,x,y,stride,stop = job
    orders=m.orders_for({'4.at':at,'4.x':x,'4.y':y})
    native=m.engine.serve.native_trial.native_tick
    orders.sort(key=lambda a:a['at'])
    if len(set(a['at'] for a in orders))!=len(orders) or not 32<at<292:
        raise ValueError(at)
    data=dict(seed=seed,bar=[at,x,y],events=[],changes=[],rejected=[])
    with m.engine.session(m.BASE,m.RECIPE,seed) as b:
        b.worker.delta=True
        prev={i:b.hp[i] for i in (41,43,45,44,48)}
        last=None
        def sample():
            nonlocal last
            actors={a[1]:a for a in b.snapshot['actorFrame'][1] if a[1] in (76000032,76000001)}
            if 76000032 not in actors:return
            targets={a[0]:b.placed.get(a[5],[-1])[0] for a in b.snapshot['actorVisualFrame'][1]}
            state=[targets.get(actors[c][0],-1) if c in actors else -2 for c in (76000032,76000001)]
            sparky=actors[76000032]
            point=[b.tick,*state,*[round(u/512-b.margin,3) for u in sparky[2:4]]]
            if last!=state or stride==1:
                data['changes'].append(point)
            last=state
            for j,h in prev.items():
                now=b.hp.get(j,0)
                if h!=now:
                    data['events'].append([j,h,now,*point])
                    prev[j]=now
        for a in orders:
            limit=min(native(a['at']),native(stop))
            while not b.done and b.tick<limit:
                b.step(min(limit,b.tick+stride if b.tick>=native(65) else limit),borrow=True)
                sample()
            if b.done or limit>=native(stop): break
            if b.try_drop(m.Drop(a['card'],a['x'],a['y'])) is None:
                data['rejected'].append(a['card'])
                break
            sample()
    return data

if __name__=='__main__':
    cfg=json.load(open(sys.argv[1]))
    jobs=list(itertools.product(*(cfg[k] for k in ("seed","at","x","y","stride")), [cfg.get("stop",520)]))
    with ProcessPoolExecutor(int(sys.argv[2]),initializer=m.init) as pool:
        for row in pool.map(trial,jobs):
            print(json.dumps(row,separators=(',',':')),flush=True)
