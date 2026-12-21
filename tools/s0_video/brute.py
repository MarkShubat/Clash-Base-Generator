"""Search E2 opening grids for a direct Spear Thrower -> Hive transition."""
import argparse
import hashlib
import itertools
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from multiprocessing.util import Finalize
from pathlib import Path

from trace import HERE, TIMES, parse, layout, CapitalEngine, Drop

DOC = json.loads((HERE/'v2.json').read_text())
BASE, RECIPE = parse(DOC)
ORDERS = RECIPE['orders']
ORDERS[14], ORDERS[15] = ORDERS[15], ORDERS[14]
for order, tick in zip(ORDERS, TIMES, strict=True):
    order['at'] = tick

def init():
    global engine
    root = Path(os.environ['ENGINE'])
    sys.path.extend(str(root/'tools'/d) for d in ['village-viewer','clash-replay'])
    import two_attacks as t
    import serve
    from composition_library import local_catalogues
    from linux_runtime import local_worker_command
    library = local_catalogues(t.attack.NoPortraits())['capital']
    t.attack.allow_fractions(serve.native_trial)
    worker = [os.environ['S0_WORKER']] if 'S0_WORKER' in os.environ else local_worker_command()
    stack = ExitStack()
    Finalize(None, stack.close, exitpriority=10)
    pool = stack.enter_context(serve.ReplayPool(1, worker_command=worker))
    engine = CapitalEngine(serve, pool, library, interval=True)

def orders_for(changes):
    orders = [a.copy() for a in ORDERS]
    for name, value in changes.items():
        index, field = name.split('.')
        if not 1 <= int(index) <= 10 or field not in ('at','x','y'):
            raise ValueError(name)
        orders[int(index)-1][field] = value
    return orders

def run(job):
    seed, changes, stride, adaptive = job
    orders = orders_for(changes)
    out = dict(seed=seed, changes=changes)
    if (any(type(a['at']) is not int or not 0 <= a['at'] < 3600 or
            not -.5 <= a['x'] < 49.5 or not -.5 <= a['y'] < 49.5 for a in orders)
            or orders[0]['at'] != 0 or any(a['at']>=b['at'] for a,b in zip(orders,orders[1:]))):
        return dict(out,status='invalid')
    native = engine.serve.native_trial.native_tick
    with engine.session(BASE, RECIPE, seed) as b:
        b.worker.delta = True
        seen = False
        for i, a in enumerate(orders,1):
            at = a['at']
            if adaptive and i == 9:
                # First available E2 tick after observing tower destruction.
                while not b.done and b.hp.get(51) and b.tick < native(1100):
                    b.step(min(native(1100), max(native(650), b.tick+stride)),borrow=True)
                if b.hp.get(51) or b.done:
                    return dict(out,status='mage_alive')
                at = (b.tick*8+24)//25
                shift = at-a['at']
                for later in orders[i-1:]:
                    later['at'] += shift
                out['barrel_tick'] = at
            limit = min(native(at),native(1400))
            while b.tick < limit and not b.done:
                b.step(min(limit,b.tick+stride if i>=10 else limit),borrow=True)
                if i<10:
                    continue
                actor = next((a for a in b.snapshot['actorFrame'][1] if a[1]==76000032),None)
                if not actor:
                    return dict(out,status='dead')
                v = next(a for a in b.snapshot['actorVisualFrame'][1] if a[0]==actor[0])
                target = b.placed.get(v[5],(-1,))[0]
                if target==56 and b.hp.get(56):
                    seen = True
                    out['pos'] = [round(x/512-b.margin,3) for x in actor[2:4]]
                if not b.hp.get(56):
                    if not seen or b.hp.get(57) or any(not b.hp.get(j) for j in (1,136,137)):
                        return dict(out,status='wrong_order')
                    if v[5] not in (-1,0) and target!=56:
                        return dict(out,status='candidate' if target==1 else 'other',
                                    target=target,tick=b.tick,hp=actor[4]/100)
            if b.done or b.tick>=native(1400):
                return dict(out,status='timeout')
            if b.try_drop(Drop(a['card'],a['x'],a['y'])) is None:
                return dict(out,status='rejected',index=i)
    return dict(out,status='timeout')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('grid',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--seeds',type=int,nargs='+',default=[300038])
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--stride',type=int,default=10)
    p.add_argument('--adaptive',action='store_true')
    args=p.parse_args()
    if args.workers<1 or not 1<=args.stride<=25:
        p.error('workers >= 1, stride 1..25')
    if layout.validate(BASE):
        raise ValueError('invalid layout')
    grids=json.loads(args.grid.read_text())
    cases={}
    for grid in grids:
        if args.adaptive and '9.at' in grid:
            p.error('9.at fixed by adaptive mode')
        for values in itertools.product(*grid.values()):
            change=dict(zip(grid,values))
            key=json.dumps(orders_for(change),sort_keys=True)
            cases.setdefault(key,change)
    signature=hashlib.sha256(Path(__file__).read_bytes()+(HERE/'v2.json').read_bytes()+
                             (HERE/'trace.py').read_bytes()).hexdigest()
    meta=dict(signature=signature,stride=args.stride,adaptive=args.adaptive)
    def key(seed,c):
        return (seed,json.dumps(c,sort_keys=True))
    done=set()
    if args.out.exists():
        with args.out.open() as f:
            if json.loads(next(f))!=meta:
                p.error('different settings or code, use a new output')
            for line in f:
                row=json.loads(line)
                done.add(key(row['seed'],row['changes']))
    else:
        args.out.write_text(json.dumps(meta)+'\n')
    jobs=[(s,c,args.stride,args.adaptive) for s in dict.fromkeys(args.seeds)
          for c in cases.values() if key(s,c) not in done]
    print(len(jobs),'new trials',flush=True)
    with args.out.open('a') as log, ProcessPoolExecutor(args.workers,initializer=init) as pool:
        for row in pool.map(run,jobs):
            print(json.dumps(row),file=log,flush=True)
            if row['status']=='candidate':
                print(row,flush=True)

if __name__=='__main__':
    main()
