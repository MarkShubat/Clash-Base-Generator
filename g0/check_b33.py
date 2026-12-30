"""Run from repository root with private B3 deck and journal."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.spatial.distance import cdist
from scipy.special import expit

from b1 import BASE, fit
from check_b32 import load

# Working footprint estimates from the B3 layouts. No combat simulation.
THREE = {'Rocket Artillery','Inferno Tower','Giant Cannon','Super Giant Post',
         'Super Dragon Post','Goblin Thrower','Mini-Minion Hive','Siege Cart Post'}
HEAVY = {'Rocket Artillery','Blast Bow'}
GROUPS = [HEAVY, {'Air Bombs','Air Defense','Rapid Rockets'},
          {'Giant Cannon','Cannon','Multi Cannon','Crusher','Multi Mortar','Bomb Tower'},
          {'Multi Mortar','Bomb Tower','Crusher','Air Bombs','Super Wizard Tower'},
          {'Super Dragon Post','Super Giant Post','Goblin Post','Siege Cart Post'}]
IGNORE = {'Wall','District Hall','Goblin Hall','Small Hut','Thatched Hut',
          'Army Camp','Spell Storage','Mine','Mega Mine'}


def geometry(items):
    guns = sorted((k,u,v) for k,u,v,*_ in items if k not in IGNORE
                  and not k.endswith(('Barracks','Factory','House','Cabin','Trap')))
    keys = np.array([g[0] for g in guns])
    radius = np.array([2 if k=='Blast Bow' else 1.5 if k in THREE else 1 for k in keys])
    pos = np.array([g[1:] for g in guns])+radius[:,None]
    gap = abs(pos[:,None]-pos[None,:])-radius[:,None,None]-radius[None,:,None]
    assert (gap.max(2)<0).sum()==len(keys)
    edges = np.linalg.norm(gap.clip(min=0),axis=2)
    np.fill_diagonal(edges,np.inf)
    close = (edges<=1).sum()/2
    # Count footprints intersected by a disk centred on each defended building.
    dist = np.linalg.norm((abs(pos[:,None]-pos[None,:])-radius[None,:,None]).clip(min=0),axis=2)
    value = 1+np.isin(keys,list(HEAVY)).astype(float)
    hits = (dist<=2)@value
    peak = np.sort(hits)[-5:].mean()
    share = ((dist<=2).sum(1)>=3).mean()
    offsets, isolation, spread = [], [], []
    d = cdist(pos,pos)
    for group in GROUPS:
        m = np.isin(keys,list(group))
        if m.sum()<2:
            continue
        offsets.append(np.linalg.norm(pos[m].mean(0)-pos[~m].mean(0)))
        isolation.append(d[m][:,~m].min(1).mean())
        spread.append(d[m][:,m].sum()/(m.sum()*(m.sum()-1)))
    return [close,peak,share,max(offsets),max(isolation),min(spread)]



def frame(items, seed=332):
    # Shuffle roles on equal square footprints, preserving occupied cells.
    def width(k):
        if k in {'Mountain Golem Barracks'}:
            return 5
        if k in {'District Hall','Flying Fortress Barracks','Mega Sparky Barracks','Army Camp','Blast Bow'}:
            return 4
        if k in THREE or k in {'Thatched Hut','Goblin Hall','Spell Storage','Wooden Cabin'} or k.endswith(('Factory','Barracks','House')):
            return 3
        return 2
    slots=sorted((k,u,v) for k,u,v,*_ in items if k not in {'Wall','Mine','Mega Mine'} and not k.endswith('Trap'))
    keys=np.array([k for k,u,v in slots])
    widths=np.array([width(k) for k in keys])
    pos=np.array([[u,v] for k,u,v in slots])+widths[:,None]/2
    gap=abs(pos[:,None]-pos[None,:])-(widths[:,None,None]+widths[None,:,None])/2
    assert (gap.max(2)<0).sum()==len(keys)
    i,j=np.where(np.triu(np.linalg.norm(gap.clip(min=0),axis=2)<=1,1))
    rng=np.random.default_rng(seed)
    ix=np.tile(np.arange(len(keys)),(513,1))
    for s in np.unique(widths):
        m=widths==s
        ix[1:,m]=rng.permuted(ix[1:,m],axis=1)
    guns=np.array([k not in IGNORE and not k.endswith(('Barracks','Factory','House','Cabin')) for k in keys])[ix]
    pairs=(guns[:,i]&guns[:,j]).sum(1)
    post=(keys=='Super Dragon Post')[ix]
    offset=None
    if post.any():
        rest=guns&~post
        offset=np.linalg.norm(post@pos/post.sum(1)[:,None]-rest@pos/rest.sum(1)[:,None],axis=1)
    return pairs,offset

def rank(z):
    return (-z).argsort().argsort()+1


def human(idx,a,b,y,mask):
    z=(np.eye(110)[a[mask]]-np.eye(110)[b[mask]])[:,idx]
    target=np.interp(y[mask],[-2,-1,0,1,2],[0,.3,.5,.7,1])
    def loss(v):
        s=z@v
        return (np.logaddexp(0,s)-target*s).sum()+.25*v@v,z.T@(expit(s)-target)+.5*v
    return rank(minimize(loss,np.zeros(len(idx)),jac=True).x)


def run(deck,journal):
    df,a,b,y,t=load(deck,journal)
    cards={k[:12]:v for k,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    geom=np.array([geometry(cards[i]['items']) for i in df.id])
    tests=[frame(cards[i]['items']) for i in df.id]
    assert np.array_equal([p[0] for p,o in tests],geom[:,0])
    expected=np.array([p[1:].mean() for p,o in tests])
    geom=np.column_stack([geom,expected,geom[:,0]-expected])
    if '--private' in sys.argv:
        for key,(pairs,offset) in zip(df.id,tests):
            print('frame',key,*(str((int(v[0]) if v is pairs else round(float(v[0]),2),
                  round(float(v[1:].mean()),2),int((v[1:]>=v[0]).sum()))) for v in (pairs,offset) if v is not None))
    dn=df.district.values
    names=sorted(set(dn))
    win,lose=np.where(y>0,a,b),np.where(y>0,b,a)
    train=t & (y!=0)
    clear=abs(y)==2
    h=np.zeros(len(df),int)
    for n in names:
        idx=np.flatnonzero(dn==n)
        h[idx]=human(idx,a,b,y,dn[a]==n)
    base=df[[f for f in BASE if f!='W']].values
    lean=np.column_stack([df[['D','T','dV','dT','P','L']],df[['C','V','G']].mean(axis=1)])
    for label,extra in [('base',[]),('near',[0]),('disk',[1,2]),('offset',[3]),
                        ('groups',[3,4,5]),('lean',[]),('lean_near',[0]),
                        ('near_offset',[0,3]),('all',list(range(6))),('lean_all',list(range(6))),
                        ('frame',[6,7]),('frame_groups',[6,7,3,4,5]),
                        ('frame_all',[6,7,1,2,3,4,5])]:
        x=np.column_stack([lean if label.startswith('lean') else base,geom[:,extra]])
        def weights(mask):
            splits=[]
            for district in names:
                m=mask & train & (dn[a]==district)
                if m.any():
                    splits.append((win[m],lose[m]))
            return fit(x,splits,.05)[1]
        pred=np.zeros(len(y))
        for k,(i,j) in enumerate(zip(a,b)):
            kept=~np.isin(a,[i,j]) & ~np.isin(b,[i,j])
            pred[k]=(x[i]-x[j])@weights(kept)
        score=np.zeros(len(df))
        r=np.zeros(len(df),int)
        for n in names:
            ix=dn==n
            score[ix]=x[ix]@weights(dn[a]!=n)
            r[ix]=rank(score[ix])
        ok=pred*y>0
        transfer=(score[a]-score[b])*y>0
        boundary=clear & ((r[a]<=5)!=(r[b]<=5))
        print(label,*(int(m.sum()) for m in
              [ok&clear,ok,ok&~t,transfer&clear,transfer,(r<=5)&(h<=5),
               (r<=5)&(h>10),(r<=9)&(h<=5),boundary&transfer,boundary]))
        print('district',*[int((ok&clear&(dn[a]==n)).sum()) for n in names])
        if label=='base':
            assert (ok&clear).sum()==96 and ok.sum()==134 and transfer.sum()==132
        if label=='near':
            assert (ok&clear).sum()==98 and ok.sum()==136
        if '--private' in sys.argv:
            print('private',dict(zip(df.id.tolist(),r.tolist())))


if __name__=='__main__':
    run(*sys.argv[1:3])
