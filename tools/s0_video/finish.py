"""Replay all promising direct Hive transitions and optional high-HP controls."""
import argparse
import copy
import json
from pathlib import Path

import brute
from skeleton_s0 import run, parse
from rl.engine import Drop

def rebuild(row):
    orders = brute.orders_for(row['changes'])
    if 'barrel_tick' in row:
        shift = row['barrel_tick'] - orders[8]['at']
        for a in orders[8:]:
            a['at'] += shift
    doc = copy.deepcopy(brute.DOC)
    doc['trace'][0]['commands'] = [[a[k] for k in ('at','card','x','y')] for a in orders]
    return doc

def verify(doc, seed):
    board, recipe = parse(doc)
    engine = brute.engine
    result = run(engine, board, recipe, seed)
    # Follow the same fixed E2 timeline at native resolution around the shot.
    summary = dict(first=None, falls={}, result=result)
    with engine.session(board, recipe, seed) as b:
        b.worker.delta = True
        saw_spear = False
        def advance(tick):
            nonlocal saw_spear
            while not b.done and b.tick < tick:
                step = 1 if 35 <= b.tick*.016 < 70 else 25
                b.step(min(tick,b.tick+step),borrow=True)
                for j in (51,56,57,1,136,137):
                    if not b.hp.get(j):
                        summary['falls'].setdefault(j, b.tick)
                actor = next((a for a in b.snapshot['actorFrame'][1] if a[1]==76000032),None)
                if actor is None:
                    continue
                v = next(a for a in b.snapshot['actorVisualFrame'][1] if a[0]==actor[0])
                target = b.placed.get(v[5],(-1,))[0]
                if target==56 and b.hp.get(56):
                    saw_spear=True
                if (saw_spear and not b.hp.get(56) and v[5] not in (-1,0)
                        and target!=56 and summary['first'] is None):
                    summary['first'] = dict(item=target,tick=b.tick,hp=actor[4]/100)
        for a in recipe['orders']:
            tick = engine.serve.native_trial.native_tick(a['at'])
            if tick>=5625:
                break
            advance(tick)
            if b.done:
                break
            b.try_drop(Drop(a['card'],a['x'],a['y']))
        advance(5625)
    f = summary['falls']
    summary['route'] = bool(summary['first'] and summary['first']['item']==1
        and 56 in f and f[56]==f.get(57) and 1 in f and f[56]<f[1]<min(f.get(136,99999),f.get(137,99999)))
    return summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('logs',nargs='+',type=Path)
    p.add_argument('--controls',type=int,default=0)
    args=p.parse_args()
    rows=[]
    for path in args.logs:
        with path.open() as f:
            next(f)
            rows.extend(json.loads(line) for line in f)
    cases=[r for r in rows if r['status']=='candidate']
    cases.extend(sorted((r for r in rows if r['status']=='other'),
                        key=lambda r:-r['hp'])[:args.controls])
    if not cases:
        print('No matching cases')
        return
    args.output.mkdir(parents=True)
    brute.init()
    for n,r in enumerate(cases):
        doc=rebuild(r)
        report=verify(doc,r['seed'])
        stem=args.output/f"{n:04}-{r['seed']}"
        stem.with_suffix('.json').write_text(json.dumps(doc))
        stem.with_suffix('.report.json').write_text(json.dumps(dict(trial=r,**report),indent=2))
        print(stem,report,flush=True)

if __name__=='__main__':
    main()
