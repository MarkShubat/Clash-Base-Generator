"""Wall-only pilot, no actual building placements. Run from repository root."""
import sys
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import ndimage as nd
from scipy.sparse.csgraph import dijkstra
from check_b4 import terrain, load_archive, signature
from check_b35 import load, solve, features
from check_b33 import human, rank


def frame(slug,walls):
    grid,land,graph=terrain(slug)
    start=grid=='deployment_zone'
    wall=np.zeros_like(land)
    for x,y in walls:
        wall[y,x]=True
    adj=nd.convolve(wall.astype(int),nd.generate_binary_structure(2,1).astype(int),mode='constant')-wall
    geom=[wall.sum(),*(np.mean(adj[wall]==k) for k in range(5)),
          nd.label(wall)[1],nd.label(wall,np.ones((3,3)))[1],
          np.mean(nd.binary_dilation(~land)[wall]),nd.distance_transform_edt(~start)[wall].mean()]
    free=land&~wall
    labels,_=nd.label(free,np.ones((3,3)))
    enclosed=free&~np.isin(labels,labels[start])
    areas=np.bincount(labels[enclosed])
    outer=free&~enclosed
    borders=wall&nd.binary_dilation(outer,np.ones((3,3)))
    padded=np.pad(labels,1)
    gain=[]
    for y,x in np.argwhere(borders):
        ids=set(padded[y:y+3,x:x+3].ravel())
        gain.append(sum(areas[i] for i in ids if i<len(areas)))
    # Eight-neighbour shortest paths with unit cost per wall entered.
    g=graph.maximum(graph.T)
    g.data[:]=wall.ravel()[g.indices]
    depth=dijkstra(g,indices=np.flatnonzero(start),min_only=True).reshape(grid.shape)
    valid=(grid=='grass')&free&np.isfinite(depth)
    assert np.array_equal(depth==0,nd.binary_propagation(start,mask=free,structure=np.ones((3,3))))
    rooms=[enclosed.sum(),sum(areas>=9),sum(areas>=25),max(areas,default=0),
           borders.sum(),max(gain,default=0),np.mean(depth[valid]),np.mean(depth[valid]>=2)]
    sites=[]
    for s in (2,3,4):
        slots=np.lib.stride_tricks.sliding_window_view(valid,(s,s)).all((-1,-2))
        z=depth[:slots.shape[0],:slots.shape[1]][slots]
        sites.extend([len(z),np.sum(z>0),np.sum(z>=2),nd.label(slots)[1]])
    return np.array(geom+rooms+sites,float)


def run(deck,journal,hof,exclude=False):
    df,a,b,y,t=load(deck,journal)
    cards={k[:12]:v for k,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    live=set(map(signature,load_archive(hof).values()))
    valid=np.array([signature(cards[k]) in live for k in df.id])
    if exclude:
        valid &= ~pd.read_csv('docs/G0-A6.csv').set_index('id').loc[df.id,'name'].str.endswith('_default').values
    walls=[frozenset((x,v) for k,x,v,*_ in cards[i]['items'] if k=='Wall') for i in df.id]
    x=np.stack([frame(d,w) for d,w in zip(df.district,walls)])
    assert np.isfinite(x).all()
    base,p,m,g,f,*_=features(df,deck)
    full=np.c_[base,p,m,g,f]
    names,d=np.unique(df.district,return_inverse=True)
    w,l=np.where(y>0,a,b),np.where(y>0,b,a)
    keep=valid[a]&valid[b]&(y!=0)
    clear=keep&(abs(y)==2)
    print('pairs,clear,control,distinct frames',keep.sum(),clear.sum(),(keep&~t).sum(),
          len(set((d[i],walls[i]) for i in np.where(valid)[0])))
    scores={}
    for name,z in [('shape',x[:,:10]),('rooms',x[:,:18]),('sites',x[:,18:]),('frame',x),('full',full),('combined',np.c_[full,x])]:
        margin=np.zeros(len(y))
        scores[name]=np.zeros(len(df))
        for j in range(len(names)):
            fit=keep&t&(d[a]!=j)
            idx=d==j
            scores[name][idx]=solve(z,w[fit],l[fit],d[w[fit]],(.05,1.,1.,0.),np.zeros(z.shape[1],int))[idx]
        margin=scores[name][w]-scores[name][l]
        print(name,*[int((margin[q]>0).sum()) for q in (keep,clear,keep&~clear,keep&~t)],
              'loss',round(float(np.logaddexp(0,-margin[keep]).mean()),4))
    labels=pd.read_csv('docs/G0-A6.csv').set_index('id').loc[df.id,'name'].to_numpy()
    hit=np.zeros(4,int)
    bottom=np.zeros(4,int)
    for col in (1,2,5,6,8,9,13,15):
        diff=x[w[clear],col]-x[l[clear],col]
        print(col,int(sum(diff>0)),int(sum(diff<0)))
    for j,n in enumerate(names):
        ids=np.where(valid&(d==j))[0]
        h=human(ids,a,b,y,valid[a]&valid[b]&(d[a]==j))
        ranks=[]
        q=keep&(d[a]==j)
        counts=[]
        for k in ('shape','frame','full','combined'):
            s=scores[k]
            counts.append(int((s[w[q]]>s[l[q]]).sum()))
            ranks.append(rank(s[ids]))
        hit += [sum((r<=5)&(h<=5)) for r in ranks]
        bottom += [sum((r>len(ids)-3)&(h<=5)) for r in ranks]
        print(n,int(q.sum()),counts)
        for i,v in enumerate(ids):
            if labels[v]=='skeleton_park_internet_05':
                print('case',len(ids),int(h[i]),[int(r[i]) for r in ranks],x[v,10:].tolist())
    print('top5',hit,'bottom3',bottom)


if __name__=='__main__':
    for skip in (False,True):
        run(*sys.argv[1:],exclude=skip)
