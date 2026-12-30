"""B3.4: learn relative layout frequencies. Run from root with B3 deck and journal."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_propagation

from check_b33 import BASE, IGNORE, THREE, fit, geometry, human, load, rank


def profile(items, grid):
    def width(k):
        if k=='Mountain Golem Barracks':
            return 5
        if k in {'District Hall','Flying Fortress Barracks','Mega Sparky Barracks','Army Camp','Blast Bow'}:
            return 4
        if k in THREE or k in {'Thatched Hut','Goblin Hall','Spell Storage','Wooden Cabin'} or k.endswith(('Factory','Barracks','House')):
            return 3
        return 2
    slots=sorted((k,u,v) for k,u,v,*_ in items if k not in {'Wall','Mine','Mega Mine'} and not k.endswith('Trap'))
    sizes=np.array([width(k) for k,u,v in slots])
    guns=np.array([k not in IGNORE and not k.endswith(('Barracks','Factory','House','Cabin')) for k,u,v in slots])
    pos=np.array([[u,v] for k,u,v in slots])+sizes[:,None]/2
    i,j=np.triu_indices(len(pos),1)
    gap=np.sort(abs(pos[i]-pos[j])-(sizes[i]+sizes[j])[:,None]/2,axis=1)
    assert (gap[:,1]>=0).all()
    # Signed overlap along the shorter axis, gap on the longer one.
    ix=np.digitize(gap[:,0],[0,1])*3+np.digitize(gap[:,1],[1,2])
    def hist(weight):
        return np.bincount(ix,weights=weight*(gap[:,1]<=3),minlength=9)[[0,1,2,3,4,5,7,8]]
    pairs=hist(guns[i]&guns[j])
    mix=hist(guns[i]!=guns[j])
    count=np.bincount(sizes)
    num=np.bincount(sizes,weights=guns,minlength=len(count))
    same=(sizes[i]==sizes[j]).astype(float)
    prob=num[sizes[i]]/count[sizes[i]]*(num[sizes[j]]-same)/(count[sizes[j]]-same)
    delta=pairs-hist(prob)
    walls=np.array([(u,v) for k,u,v,*_ in items if k=='Wall'])
    free=np.isin(grid,['grass','deployment_zone','bridge','rail'])
    free[walls[:,1],walls[:,0]]=False
    for (k,u,v),s in zip(slots,sizes):
        if k!='Mega Tesla':
            free[v:v+s,u:u+s]=False
    start=grid=='deployment_zone'
    reach=binary_propagation(start&free,mask=free)
    yy,xx=np.where(reach)
    points=np.column_stack([xx,yy])
    exposed=(abs(walls[:,None]-points).sum(2)==1).any(1)
    # All walls and those bordering the open component. No unit targeting assumptions.
    d=np.linalg.norm((abs(walls[:,None]+.5-pos[guns])-sizes[guns,None]/2).clip(min=0),axis=2)
    def curve(mask):
        return [((d[mask]<=r).sum()/len(walls)) for r in (1,3,5,7)]
    wall=curve(np.ones(len(walls),bool))
    front=[exposed.mean(),*curve(exposed)]
    # Local covariance of defence density and accessible wall proximity.
    centers=pos[guns]
    local=np.linalg.norm((abs(centers[:,None]-centers)-sizes[guns,None]/2).clip(min=0),axis=2)
    joint=[]
    for r in (3,5,7):
        density=(local<=r).sum(0)-1
        cover=(d[exposed]<=r).sum(0)
        joint.extend([np.mean(density*cover),np.mean((density-density.mean())*cover)])
    return pairs,mix,delta,wall,front,joint


def run(deck,journal):
    df,a,b,y,t=load(deck,journal)
    cards={k[:12]:v for k,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    grids={n:np.array(json.loads(Path('district_topologies',n+'_topology.json').read_bytes())['map']['cells'])
           for n in set(df.district)}
    rows=[profile(cards[i]['items'],grids[n]) for i,n in zip(df.id,df.district)]
    p,m,z,w,f,joint=map(np.array,zip(*rows))
    g=np.array([geometry(cards[i]['items'])[3:] for i in df.id])
    # Remove total count to isolate the distribution of directions at each gap.
    shares=p.copy()
    for ix in ([0,3],[1,4,6],[2,5,7]):
        shares[:,ix]/=np.maximum(1,p[:,ix].sum(1,keepdims=True))
    near=p[:,[0,1,3,4]].sum(1,keepdims=True)
    if '--private' in sys.argv:
        for i,key in enumerate(df.id):
            print('inspect',key,m[i].astype(int).tolist(),joint[i].round(2).tolist(),p[i].astype(int).tolist(),z[i].round(1).tolist(),f[i].round(2).tolist())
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
    variants={'base':[], 'near':[near], 'pairs':[p], 'mix':[m], 'delta':[z],
              'shares':[shares], 'near_shares':[near,shares], 'wall':[w], 'front':[f],
              'pairs_front':[p,f], 'delta_front':[z,f], 'groups_pattern':[g,p,f],
              'groups_delta':[g,z,f], 'groups_shares':[g,near,shares,f],
              'mixed_groups':[g,m], 'mixed_front':[g,m,f], 'mixed_joint':[g,m,joint],
              'joint':[joint], 'both':[p,m], 'both_groups':[p,m,g],
              'both_front':[p,m,g,f], 'both_joint':[p,m,g,joint]}
    for label,blocks in variants.items():
        x=np.column_stack([base,*blocks])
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
        matched=clear & (abs(near[a,0]-near[b,0])<=5)
        mixed=m[:,[0,1,3,4]].sum(1)
        print('matched',int(matched.sum()),int((matched & (mixed[win]>mixed[lose])).sum()),
              int((matched & transfer).sum()))
        if label=='base':
            assert (ok&clear).sum()==96 and ok.sum()==134 and transfer.sum()==132
        if label=='near':
            assert (ok&clear).sum()==98 and ok.sum()==136
        if '--private' in sys.argv:
            print('private',dict(zip(df.id.tolist(),r.tolist())))


if __name__=='__main__':
    run(*sys.argv[1:3])
