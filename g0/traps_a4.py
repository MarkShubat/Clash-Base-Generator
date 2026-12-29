"""R27.6, E5 catalog and full pilot JSONs. Static geometry only."""
import argparse
import json
from multiprocessing import Pool
from pathlib import Path
import random

import numpy as np
from scipy.ndimage import binary_propagation
from scipy.spatial.distance import cdist
from coverage_a1 import maps, stats
from pilot import measure, t

DIR = dict(ne=(1,0), se=(0,1), sw=(-1,0), nw=(0,-1))
MINES = ('Mine','Mega Mine')


def center(i):
    return np.array(t.pos(i)) + np.array(t.size(i))/2


def run(args):
    path, n, near = args
    row = measure(path)
    slug = row['district']
    board = json.loads(path.read_bytes())
    rng = random.Random(int(row['board'][:16],16))
    layers, _ = maps(board,slug)
    free = layers['walk'] & ~layers['walls'] & ~layers['built']
    closed = layers['walls'].copy()
    traps, defenses = [], []
    for i in t.items(board):
        k = i['key']
        if t.CAT[k]['kind']=='trap':
            traps.append(i)
        elif k!='Wall':
            if k not in {'District Hall','Goblin Hall','Small Hut','Thatched Hut','Army Camp','Spell Storage'} and not k.endswith(('Barracks','Factory','House','Cabin')):
                defenses.append(center(i))
            if k!='Mega Tesla':
                x,y = t.pos(i)
                w,h = t.size(i)
                closed[max(0,y-4):y+h+4,max(0,x-4):x+w+4] = True
    zone = binary_propagation(layers['start'],structure=np.ones((3,3)),mask=layers['walk'] & ~closed)
    z = np.argwhere(zone)[:,::-1]+.5
    grid = np.indices((50,50))[::-1].reshape(2,-1).T+.5
    d = cdist(grid,defenses).min(1)
    targets = grid[free.ravel() & (d<=5)]
    air = grid[d<=5]
    modes = [i.get('mode','ground' if i['key'] in MINES else None) for i in traps]
    keys = [i['key'] for i in traps]
    radii = [float(stats('traps',i['key'],i['level'])['TriggerRadius'])/100 for i in traps]
    slots = {}
    for w,h in set(map(t.size,traps)):
        slots[w,h] = [(x,y) for x,y in sorted(t.ground(slug))
                      if free[y,x] and x+w<=50 and y+h<=50 and free[y:y+h,x:x+w].all()
                      and all((u,v) in t.ground(slug) for u in range(x,x+w) for v in range(y,y+h))]
        if near:
            ds = cdist(np.array(slots[w,h])+np.array([w,h])/2,defenses).min(1)
            slots[w,h] = [p for p,v in zip(slots[w,h],ds) if v<=near]
    order = sorted(range(len(traps)),key=lambda j:-t.size(traps[j])[0])

    def relocate():
        used = set()
        out = [None]*len(traps)
        for j in order:
            i = traps[j]
            for _ in range(500):
                x,y = rng.choice(slots[t.size(i)])
                candidate = dict(i,x=x,y=y)
                area = t.cells(candidate)
                if not area & used:
                    out[j] = candidate
                    used |= area
                    break
            else:
                raise ValueError(path)
        return out

    def geometry(items):
        pts = np.array(list(map(center,items)))
        depth = np.minimum(cdist(pts,z).min(1)/35,1).mean()*100
        proximity = np.exp(-cdist(pts,defenses).min(1)/4).mean()*100
        fixed = dict(depth=depth, proximity=proximity,T=(depth+proximity)/2)
        gm = cdist(pts,targets)<=np.array(radii)[:,None]
        am = cdist(pts,air)<=np.array(radii)[:,None]
        rays = {}
        for j,k in enumerate(keys):
            if k=='Log Trap':
                for mode,vec in DIR.items():
                    dx,dy = (targets-pts[j]).T
                    along = dx*vec[0]+dy*vec[1]
                    rays[j,mode] = (along>0)&(along<=radii[j])&(abs(dx*vec[1]-dy*vec[0])<=1)

        def score(settings):
            g = np.zeros(len(targets),bool)
            a = np.zeros(len(air),bool)
            logs = np.zeros_like(g)
            for j,(k,m) in enumerate(zip(keys,settings)):
                if k=='Log Trap':
                    logs |= rays[j,m]
                elif k in MINES:
                    if m=='ground':
                        g |= gm[j]
                    else:
                        a |= am[j]
            result = dict(fixed,ground=100*g.mean(),air=100*a.mean())
            if rays:
                result['log'] = 100*logs.mean()
            return result
        return score

    original = geometry(traps)
    baseline = original(modes)
    np.testing.assert_allclose(baseline['T'],row['T'])
    groups = {k:[j for j,v in enumerate(keys) if k==v] for k in t.L.MODES}
    samples = {k:[] for k in ('positions','modes','both','shuffle')}
    raw = t.items(board)
    static = [i for i in raw if t.CAT[i['key']]['kind']!='trap']
    for _ in range(n):
        moved = relocate()
        change = [rng.choice(t.L.MODES[k]) if k in t.L.MODES else None for k in keys]
        shuffle = modes.copy()
        for ids in groups.values():
            for j,l in zip(ids,rng.sample(ids,len(ids))):
                shuffle[j] = modes[l]
        other = geometry(moved)
        for name,items,settings,fn in [('positions',moved,modes,other),('modes',traps,change,original),
                                       ('both',moved,change,other),('shuffle',traps,shuffle,original)]:
            copy = [dict(i,mode=m) if m else i for i,m in zip(items,settings)]
            if not t.valid(slug,t.doc(slug,static+copy)):
                raise ValueError((path,name))
            samples[name].append(fn(settings))
    out = dict(file=path.stem,district=slug,board=row['board'],base=baseline,
               mines=sum(k in MINES for k in keys),air_count=modes.count('air'),n=n,near=near)
    for name,batch in samples.items():
        out[name] = {}
        for key,value in baseline.items():
            diff = np.round([value-v[key] for v in batch],9)
            out[name][key] = dict(delta=diff.mean(),pct=100*((diff>0).mean()+.5*(diff==0).mean()),
                                  ties=int((diff==0).sum()))
    return out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('files',type=Path,nargs='+')
    p.add_argument('--n',type=int,default=128)
    p.add_argument('--jobs',type=int,default=6)
    p.add_argument('--near',type=float,default=0)
    a = p.parse_args()
    with Pool(a.jobs) as pool:
        for row in pool.imap(run,[(f,a.n,a.near) for f in a.files]):
            print(json.dumps(row,allow_nan=False),flush=True)
