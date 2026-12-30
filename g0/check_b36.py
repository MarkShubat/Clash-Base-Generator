"""Static fixed-slot search, private B3 inputs. See docs/G0-B36.md."""
import csv
import json
import sys
from math import comb
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import distance_transform_edt
from scipy.spatial.distance import cdist

from check_b33 import GROUPS, HEAVY, IGNORE
from check_b35 import features

SPLASH = HEAVY | {'Multi Mortar','Air Bombs','Bomb Tower','Crusher'}
SPECIAL = {'Reflector','Goblin Thrower','Mega Tesla'}
MODELS = ['pairs','mixed_front','groups_shares']


def catalog(path):
    sizes = json.loads(Path('web/layout-editor/data/object_catalog.json').read_bytes())
    widths = {r['name']:r['width'] for r in sizes['buildings']+sizes['traps']}
    rows = {}
    with open(path,encoding='utf-8-sig') as fh:
        reader = csv.DictReader(fh)
        next(reader)
        for row in reader:
            if row['Name']:
                k,record = row['Name'],{}
            record.update({key:v for key,v in row.items() if v})
            rows[k,int(row['BuildingLevel'])] = record.copy()
    return widths,rows


class Board:
    def __init__(self,card,cat):
        widths,rows = cat
        self.card = card
        items = card['items']
        grid = np.array(json.loads(Path('district_topologies',card['district']+'_topology.json').read_bytes())['map']['cells'])
        built = np.zeros((50,50),bool)
        free = np.isin(grid,['grass','deployment_zone','bridge','rail'])
        guns,others = [],[]
        for idx,(k,x,y,lv,_) in enumerate(items):
            s = widths[k]
            if k=='Wall':
                free[y,x] = False
                continue
            if k.endswith('Trap') or k in ('Mine','Mega Mine'):
                continue
            built[y:y+s,x:x+s] = True
            r = rows[k,lv]
            if 'AttackRange' in r and k not in SPECIAL and 'DefenceTroopCharacter' not in r:
                guns.append(idx)
            elif k not in IGNORE and not k.endswith(('House','Cabin','Barracks','Factory')):
                others.append(idx)
        self.idx = np.array(guns)
        n = len(guns)
        self.orig = np.arange(n)
        allkeys = np.array([items[i][0] for i in guns+others])
        self.key = allkeys[:n]
        self.size = np.array([widths[k] for k in self.key])
        xy = np.array([items[i][1:3] for i in guns+others])+np.array([widths[k] for k in allkeys])[:,None]/2
        self.xy = xy
        self.dist = cdist(xy,xy)
        self.groups = [np.isin(allkeys,list(group)) for group in GROUPS]
        self.groups = [m for m in self.groups if m.sum()>=2]
        self.heavy = np.isin(self.key,list(HEAVY))
        self.splash = np.isin(self.key,list(SPLASH))
        self.types = [np.where(self.key==k)[0] for k in np.unique(self.key)]
        dist = self.dist[:n,:n].copy()
        np.fill_diagonal(dist,np.inf)
        self.near = [dist<=r for r in [10,14]]
        degree = self.near[0].sum(1)
        density = np.minimum(degree/8,1)
        self.fixed = density.mean()+np.sort(density)[:int(np.ceil(n/4))].mean()
        expected = []
        for group in self.types:
            eligible = self.size==self.size[group[0]]
            den = comb(int(eligible.sum()),len(group))
            expected.append(np.mean([1-comb(int(eligible.sum()-q),len(group))/den
                                     for q in self.near[1][:,eligible].sum(1)]))
        self.expected = 100*np.mean(expected)
        rs = [rows[items[i][0],items[i][3]] for i in guns]
        self.lo = np.array([float(r.get('MinAttackRange',0))/100 for r in rs])
        self.hi = np.array([float(r['AttackRange'])/100 for r in rs])
        self.modes = np.array([[r.get(k+'Targets')=='TRUE' for r in rs] for k in ['Ground','Air']])
        region = distance_transform_edt(~built)<=2
        self.masks = []
        self.counts = []
        for mode,area in zip(self.modes,[region & free & ~built,region]):
            points = np.argwhere(area)[:,::-1]+.5
            self.counts.append(len(points))
            ds = cdist(xy[:n],points)
            masks = {}
            for k in np.where(mode & self.splash)[0]:
                masks[k] = [int.from_bytes(np.packbits(v),'little') for v in
                            ((ds>=self.lo[k]) & (ds<=self.hi[k]))]
            self.masks.append(masks)
        self.swaps = np.array([(i,j) for i in range(n) for j in range(i)
                               if self.size[i]==self.size[j] and self.key[i]!=self.key[j]])

    def evaluate(self,u):
        # u maps each original gun to its destination slot.
        b,n = u.shape
        assert np.all(self.size[u]==self.size) and np.all(np.sort(u)==self.orig)
        var = []
        for near in self.near:
            covered = sum(near[u[:,group]].any(1).sum(1) for group in self.types)
            var.append(covered*100/(n*len(self.types)))
        d = self.dist[u[:,:,None],u[:,None,:]]
        valid = (d<=10)&(d>0)&(d>=self.lo[None,:,None])&(d<=self.hi[None,:,None])
        mutual = np.zeros(b)
        for mode in self.modes:
            m = valid & mode[None,:,None]
            mutual += np.minimum((m&m.transpose(0,2,1)).sum(2)/8,1).mean(1)/2
        graph = self.fixed+var[0]/100+mutual
        if self.heavy.any():
            graph += np.minimum((d[:,self.heavy][:,:,~self.heavy]<=10).sum(2)/8,1).mean(1)
        graph *= 100/(4+int(self.heavy.any()))
        def union(row,ms):
            bits = 0
            for k,m in ms.items():
                bits |= m[row[k]]
            return bits.bit_count()
        p = np.zeros(b)
        for ms,total in zip(self.masks,self.counts):
            count = np.array([union(row,ms) for row in u])
            p += (100-np.round(100*(total-count)/total,3))/2
        full = np.column_stack([u,np.broadcast_to(np.arange(n,len(self.xy)),(b,len(self.xy)-n))])
        offs,isol,spread = [],[],[]
        for m in self.groups:
            i,j = full[:,m],full[:,~m]
            offs.append(np.linalg.norm(self.xy[i].mean(1)-self.xy[j].mean(1),axis=1))
            isol.append(self.dist[i[:,:,None],j[:,None,:]].min(2).mean(1))
            spread.append(self.dist[i[:,:,None],i[:,None,:]].sum((1,2))/(i.shape[1]*(i.shape[1]-1)))
        return np.column_stack([var[1],var[1]-self.expected,p,graph,
                                np.max(offs,0),np.max(isol,0),np.min(spread,0)])

    def materialize(self,u):
        items = [row.copy() for row in self.card['items']]
        for i,j in zip(self.idx,self.idx[u]):
            items[i][1:3] = self.card['items'][j][1:3]
        return dict(self.card,items=items)


def prepare(deck,table,freeze):
    cat = catalog(table)
    cards = {i[:12]:v for i,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    df = pd.read_csv('docs/G0-A6.csv')
    base,p,m,g,f,s,near = features(df,deck)
    ref = [np.c_[base,p],np.c_[base,g,m,f],np.c_[base,g,near,s,f]]
    weights = json.loads(next(l[7:] for l in Path(freeze).read_text().splitlines() if l.startswith('frozen ')))
    scores = np.column_stack([x@weights[k] for k,x in zip(MODELS,ref)])
    coeff = np.array([weights[k][3:5]+weights[k][6:8]+([0.]*3 if k=='pairs' else weights[k][9:12]) for k in MODELS])
    reference = np.c_[base[:,[3,4,6,7]],g]
    boards = [Board(cards[i],cat) for i in df.id]
    actual = np.vstack([b.evaluate(b.orig[None]) for b in boards])
    print('max error',abs(actual-reference).max(0),flush=True)
    np.testing.assert_allclose(actual,reference,atol=1e-6,rtol=0)
    return df,boards,scores,coeff,actual


def coverage(board,mode):
    # Same bands as P, including direct stationary fire.
    widths = json.loads(Path('web/layout-editor/data/object_catalog.json').read_bytes())
    size = {r['name']:r['width'] for r in widths['buildings']}
    built = np.zeros((50,50),bool)
    for k,x,y,*_ in board.card['items']:
        if k in size and k!='Wall':
            s = size[k]
            built[y:y+s,x:x+s] = True
    region = distance_transform_edt(~built)<=2
    if mode==0:
        grid = np.array(json.loads(Path('district_topologies',board.card['district']+'_topology.json').read_bytes())['map']['cells'])
        region &= np.isin(grid,['grass','deployment_zone','bridge','rail']) & ~built
        for k,x,y,*_ in board.card['items']:
            if k=='Wall':
                region[y,x] = False
    xy = np.argwhere(region)[:,::-1]+.5
    assert len(xy)==board.counts[mode]
    ds = cdist(board.xy[:len(board.idx)],xy)
    return {k:[int.from_bytes(np.packbits(v),'little') for v in
               ((ds>=board.lo[k]) & (ds<=board.hi[k]))] for k in np.where(board.modes[mode])[0]}


def search(arg):
    ident,b,coef,original = arg
    masks = coverage(b,1)
    land = coverage(b,0)
    def gap(row,ms=masks,mode=1):
        bits = 0
        for k,m in ms.items():
            bits |= m[row[k]]
        return 100*(1-bits.bit_count()/b.counts[mode])
    initial = gap(b.orig)
    ground = gap(b.orig,land,0)
    data = {}
    for mode in ('random','mean','stress','guard'):
        rng = np.random.default_rng(int(ident,16))
        best = b.orig.copy()
        value = 0.
        curve = []
        for step in range(32):
            u = np.tile(best,(64,1))
            if mode=='random':
                for size in np.unique(b.size):
                    m = b.size==size
                    u[:,m] = rng.permuted(u[:,m],axis=1)
            else:
                for count in (64,32,16):
                    i,j = b.swaps[rng.integers(len(b.swaps),size=count)].T
                    a = np.arange(count)
                    u[a,i],u[a,j] = u[a,j],u[a,i]
            gains = (b.evaluate(u)-original)@coef.T
            objective = gains.mean(1)
            if mode=='guard':
                keep = [gap(row)<=initial and gap(row,land,0)<=ground for row in u]
                objective = np.where(keep,objective,-np.inf)
            if mode=='stress':
                holes = np.array([gap(row) for row in u])-initial
                objective = np.where(gains.min(1)>.25,100+holes, gains.min(1))
            k = objective.argmax()
            if objective[k]>value:
                value = objective[k]
                best = u[k].copy()
            if step in (0,7,31):
                curve.append(float(((b.evaluate(best[None])[0]-original)@coef.T).mean()))
        delta = b.evaluate(best[None])[0]-original
        data[mode] = dict(u=best.tolist(),land=gap(best,land,0),gain=(delta@coef.T).tolist(),gap=gap(best),
                          changed=int((b.key!=b.key[best]).sum()),delta=delta.tolist(),curve=curve)
    return dict(id=ident,initial=initial,ground=ground,**data)


def main(deck,table,freeze,out):
    from multiprocessing import Pool
    df,boards,scores,coeff,actual = prepare(deck,table,freeze)
    work = [(row.id,boards[i],coeff,actual[i]) for i,row in df.iterrows() if row.split=='train']
    assert len(work)==102
    with Pool(4) as pool,open(out,'x') as fh:
        for row in pool.imap(search,work):
            print(json.dumps(row),file=fh,flush=True)


if __name__=='__main__':
    main(*sys.argv[1:])
