"""Matched fixed-slot pilot. Run from repository root; see docs/G11.md."""
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import binary_propagation
from scipy.spatial.distance import cdist

from check_b4 import terrain
from check_b36 import Board, catalog
from pilot_g1 import tune, score, metrics
from verify_g1 import unseen

KEY = ('Blast Bow','Rocket Artillery','Inferno Tower','Giant Cannon','Multi Mortar')


class Protect:
    def __init__(self,mode,card,cat):
        self.mode = mode
        grid,walk,_ = terrain(card['district'])
        free = walk.copy()
        for k,x,y,*_ in card['items']:
            if k=='Wall':
                free[y,x] = False
            elif k not in ('Mine','Mega Mine','Mega Tesla') and not k.endswith('Trap'):
                w = cat[0][k]
                free[max(0,y-4):y+w+4,max(0,x-4):x+w+4] = False
        zone = binary_propagation(grid=='deployment_zone',structure=np.ones((3,3)),mask=free)
        self.points = np.argwhere(zone)[:,::-1]+.5

    def setup(self,b):
        self.b = b
        self.groups = [np.where(b.key==k)[0] for k in KEY if k in b.key]
        self.ids = np.concatenate(self.groups)
        if self.mode=='lock':
            b.swaps = b.swaps[~np.isin(b.swaps,self.ids).any(1)]
        xy = b.xy[b.orig]
        self.depth = cdist(xy,self.points).min(1)
        self.central = np.linalg.norm(xy-xy.mean(0),axis=1)
        self.center_limit = np.median(self.central)
        d = cdist(xy,xy)
        self.cover = (d[None]>=b.lo[:,None,None]) & (d[None]<=b.hi[:,None,None]) & (d[None]>0)
        self.cover &= b.modes[0,:,None,None]
        self.initial = self.support(b.orig)
        self.usual = max(1,np.median(self.initial))

    def support(self,u):
        return self.cover[self.b.orig,u].sum(0)

    def accept(self,u):
        if self.mode!='flex':
            return True
        support = self.support(u)
        for ids in self.groups:
            old = ids[self.depth[ids].argsort()]
            new = u[ids][self.depth[u[ids]].argsort()]
            # Match equal types by depth. Allow a central alternative if well supported.
            for i,j in zip(old,new):
                if self.depth[j]>=self.depth[i]-2:
                    continue
                if (self.central[j]>self.center_limit or self.depth[j]<np.median(self.depth)
                    or support[j]<max(self.usual,self.initial[i])):
                    return False
        return True


def run(task):
    name,ident,card,cat,weights = task
    b = Board(card,cat)
    ref = metrics(card,cat,b)
    start = score(card,cat,weights)
    out = dict(name=name,id=ident,baseline=ref.tolist(),unseen=unseen(card,cat).tolist())
    for mode in ('plain','lock','flex'):
        policy = Protect(mode,card,cat)
        rng = np.random.default_rng([int(ident[:8],16),110])
        c = tune(card,cat,weights,ref,rng,policy)
        final = Board(c,cat)
        pos = {tuple(x):i for i,x in enumerate(b.xy[b.orig])}
        u = np.array([pos[tuple(x)] for x in final.xy[final.orig]])
        assert np.array_equal(np.sort(u),b.orig) and (b.size==b.size[u]).all()
        assert policy.accept(u)
        stats = metrics(c,cat,final)
        assert (stats<=ref).all()
        gain = score(c,cat,weights)-start
        moved = int((b.key[policy.ids]!=b.key[u[policy.ids]]).sum())
        if mode=='lock':
            assert (u[policy.ids]==policy.ids).all()
        drop = max(policy.depth[g].min()-policy.depth[u[g]].min() for g in policy.groups)
        out[mode] = dict(candidate=c,delta=gain.tolist(),changed=int((b.key!=b.key[u]).sum()),
                         key=moved,drop=float(drop),after=stats.tolist(),unseen=unseen(c,cat).tolist())
    return out


def main(deck,table,freeze,out):
    cat = catalog(table)
    cards = {k[:12]:v for k,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    weights = json.loads(next(l[7:] for l in Path(freeze).read_text().splitlines() if l.startswith('frozen ')))
    df = pd.read_csv('docs/G0-A6.csv')
    jobs = [(r['name'],r.id,cards[r.id],cat,weights) for _,r in df.iterrows()
            if r.split=='train' and r['name'].endswith(('_internet_02','_tournament_03'))]
    assert len(jobs)==16
    with Pool(4) as pool,open(out,'x') as fh:
        for row in pool.imap(run,jobs):
            print(json.dumps(row),file=fh,flush=True)


if __name__=='__main__':
    main(*sys.argv[1:])
