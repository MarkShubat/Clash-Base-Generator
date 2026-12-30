"""Score private HOF export without refitting. Run from project root."""
import csv
from itertools import combinations
import tempfile
import hashlib
import json
import random
import sys
import zipfile
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage as nd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial.distance import cdist

from check_b33 import IGNORE
from check_b35 import features
from check_b36 import Board, catalog


@lru_cache(None)
def terrain(slug):
    grid = np.array(json.loads(Path('district_topologies',slug+'_topology.json').read_bytes())['map']['cells'])
    walk = np.isin(grid,['grass','deployment_zone','bridge','rail'])
    y,x = np.where(walk)
    src,dst,cost = [],[],[]
    for dx,dy in [(1,0),(0,1),(1,1),(-1,1)]:
        u,v = x+dx,y+dy
        ok = (u>=0)&(u<50)&(v<50)&walk[v%50,u%50]
        src.extend((50*y+x)[ok])
        dst.extend((50*v+u)[ok])
        cost.extend([np.hypot(dx,dy)]*sum(ok))
    return grid,walk,csr_matrix((cost,(src,dst)),shape=(2500,2500))


def signature(c):
    return tuple(sorted(tuple(i) for i in c['items']))


def measure(c,cat,batches):
    grid,walk,graph = terrain(c['district'])
    closed = np.zeros_like(walk)
    wall = closed.copy()
    built = closed.copy()
    used = closed.copy()
    guns,traps,sizes = [],[],[]
    for k,x,y,lv,mode in c['items']:
        s = cat[0][k]
        assert 0<=x<=50-s and 0<=y<=50-s and lv>0
        area = np.s_[y:y+s,x:x+s]
        assert not used[area].any() and (grid[area]=='grass').all()
        used[area] = True
        if k=='Wall':
            wall[area] = True
        elif k.endswith('Trap') or k in ('Mine','Mega Mine'):
            traps.append([x+s/2,y+s/2])
            sizes.append(s)
        else:
            built[area] = True
            if k!='Mega Tesla':
                closed[max(0,y-4):y+s+4,max(0,x-4):x+s+4] = True
            if k not in IGNORE and not k.endswith(('House','Cabin','Barracks','Factory')):
                guns.append([x+s/2,y+s/2])
    guns = np.array(guns)
    zone = nd.binary_propagation(grid=='deployment_zone',structure=np.ones((3,3)),mask=walk&~closed&~wall)
    z = np.argwhere(zone)[:,::-1]+.5
    dist = dijkstra(graph,directed=False,indices=np.flatnonzero(zone),min_only=True).reshape(50,50)
    ground = dist[guns[:,1].astype(int),guns[:,0].astype(int)]
    D = 100*min(1,np.mean(np.minimum(ground,50)+cdist(guns,z).min(1))/70)
    C = 100*np.minimum((cdist(guns,guns)<=7).sum(1)-1,8).mean()/8
    L = 100*(wall&nd.binary_dilation(~walk)).sum()/wall.sum()
    def quality(p):
        return 50*(np.exp(-cdist(p,guns).min(1)/4)+np.minimum(1,cdist(p,z).min(1)/35))
    T = quality(traps).mean()
    board = Board(c,cat)
    V,dV,P,G,*_ = board.evaluate(board.orig[None])[0]
    delta = [0.]
    if batches:
        slots = {}
        for s in set(sizes):
            free = (grid=='grass')&~built&~wall
            positions = [(x,y) for x in range(51-s) for y in range(51-s)
                         if free[y:y+s,x:x+s].all()]
            centers = np.array(positions)+s/2
            slots[s] = [(sum(1<<int((y+j)*50+x+i) for i in range(s) for j in range(s)),float(q))
                        for (x,y),q,d in zip(positions,quality(centers),cdist(centers,guns).min(1)) if d<=6]
            assert slots[s]
        rng = random.Random(hashlib.sha256(repr(signature(c)).encode()).digest())
        order = sorted(sizes,reverse=True)
        delta = []
        for _ in range(batches):
            total = 0.
            for _ in range(128):
                taken = 0
                for s in order:
                    for attempt in range(500):
                        mask,q = rng.choice(slots[s])
                        if not taken & mask:
                            taken |= mask
                            total += q
                            break
                    else:
                        raise ValueError('No free trap position')
            delta.append(T-total/(128*len(order)))
    return np.array([D,C,T,V,dV,np.mean(delta),P,G,L]),np.array(delta)


def load_archive(path):
    result = {}
    with zipfile.ZipFile(path) as archive:
        for p in archive.namelist():
            parts = p.split('/')
            if not p.endswith('.json') or parts[1] not in ('hall_of_fame','inbox'):
                continue
            b = json.loads(archive.read(p))['board']
            name = Path(p).stem
            assert name not in result
            result[name] = dict(district=parts[2],items=[[i['key'],i['x'],i['y'],i['level'],i.get('mode')]
                                                        for i in b['items']])
    return result


def run(path,deck,table,freeze,out):
    df = pd.read_csv('docs/G0-A6.csv')
    cat = catalog(table)
    cards = {i[:12]:v for i,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    active = load_archive(path)
    seen = {signature(c) for c in cards.values()}
    assert len({signature(c) for c in active.values()})==len(active)
    fresh = {n:c for n,c in active.items() if signature(c) not in seen}
    inventory = {c['district']:Counter(i[0] for i in c['items']) for c in cards.values()}
    for c in fresh.values():
        assert inventory[c['district']]==Counter(i[0] for i in c['items'])
    print(len(active),len(fresh),Counter(c['district'] for c in fresh.values()))
    base,p,m,g,f,s,near = features(df,deck)
    old = np.vstack([measure(cards[k],cat,0)[0] for k in df.id])
    old[:,5] = base[:,5]
    print('error excluding dT',abs(old-base).max(0))
    np.testing.assert_allclose(old,base,atol=1e-6,rtol=0)
    weights = json.loads(next(l[7:] for l in Path(freeze).read_text().splitlines() if l.startswith('frozen ')))
    def scores(base,p,m,g,f,s,near):
        return np.column_stack([mat@weights[k] for k,mat in
                                [('base',base),('pairs',np.c_[base,p]),('mixed_front',np.c_[base,g,m,f]),
                                 ('groups_shares',np.c_[base,g,near,s,f])]])
    before = scores(base,p,m,g,f,s,near)
    vals,deltas = zip(*(measure(c,cat,8) for c in fresh.values()))
    temp = pd.DataFrame(vals,columns=['D','C','T','V','dV','dT','P','G','L'])
    temp['id'] = [hashlib.sha256(repr(signature(c)).encode()).hexdigest()[:12] for c in fresh.values()]
    temp['district'] = [c['district'] for c in fresh.values()]
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder,'cards.json')
        tmp.write_text(json.dumps(dict(cards=dict(zip(temp.id,fresh.values())))))
        after = scores(*features(temp,tmp))
    all_scores = np.vstack([before,after])
    sn = np.r_[df.district.values,temp.district.values]
    present = {signature(c) for c in active.values()}
    current = np.array([signature(cards[k]) in present for k in df.id]+[True]*len(fresh))
    assert current.sum()==len(active)
    def walls(c):
        return {(x,y) for k,x,y,*_ in c['items'] if k=='Wall'}
    overlaps = []
    for c in fresh.values():
        a = walls(c)
        for other in [*cards.values(),*fresh.values()]:
            if other is c or c['district']!=other['district']:
                continue
            b = walls(other)
            overlaps.append(len(a&b)/len(a|b))
    print('max wall Jaccard',max(overlaps))
    noise = (np.array(deltas)-np.mean(deltas,axis=1,keepdims=True))[:,:,None]*np.array([weights[k][5] for k in ['base','pairs','mixed_front','groups_shares']])
    print('max single batch deviation',abs(noise).max())
    pairs = [(i,j) for i,j in combinations(range(len(temp)),2) if temp.district[i]==temp.district[j]]
    def compare(x):
        return np.array([np.sign(x[i,1:]-x[j,1:]) for i,j in pairs])
    signs = compare(after)
    print('unanimous',int((abs(signs.sum(1))==3).sum()),len(pairs))
    print('pair directions changed by batch',np.sum([compare(after+batch)!=signs for batch in noise.transpose(1,0,2)],axis=(0,1)))
    result = []
    for i,name in enumerate(fresh):
        mask = current & (sn==temp.district[i])
        r = 1+(all_scores[mask]>after[i]).sum(0)
        older = before[df.district.values==temp.district[i]]
        result.append([name,temp.id[i],int(mask.sum()),*r,*after[i].round(8),*np.sum(older<after[i],0)])
    with open(out,'x',encoding='utf-8-sig') as fh:
        w = csv.writer(fh)
        models = ['base','pairs','mixed_front','groups_shares']
        w.writerow(['name','id','district_size']+[label+'_'+k for label in ('rank','score','old_below') for k in models])
        w.writerows(sorted(result,key=lambda v:(v[0].split('_tournament')[0],v[5])))
    print('new top5',np.sum(np.array([r[3:7] for r in result])<=5,axis=0))


if __name__=='__main__':
    run(*sys.argv[1:])
