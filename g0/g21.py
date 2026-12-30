"""G2.1. Independent fills using walls and district inventory only."""
import json
import sys
from pathlib import Path
from multiprocessing import Pool
from collections import Counter
import numpy as np
import pandas as pd
from scipy.ndimage import distance_transform_edt
from scipy.spatial.distance import cdist
from check_b4 import load_archive, signature, terrain
from check_b36 import Board, catalog
from pilot_g1 import metrics, score, tune
from g12 import Guided, CORE, points
from verify_g1 import unseen


def trap(k):
    return k.endswith('Trap') or k in ('Mine','Mega Mine')


def generate(c,cat,rng):
    width=cat[0]
    grid=terrain(c['district'])[0]
    walls=sorted(i for i in c['items'] if i[0]=='Wall')
    inventory=sorted(((i[0],i[3],i[4]) for i in c['items'] if i[0]!='Wall'),key=str)
    free=grid=='grass'
    for _,x,y,*_ in walls:
        free[y,x]=False
    slots={}
    depth=distance_transform_edt(grid!='deployment_zone')
    for s in set(width[k] for k,_,_ in inventory):
        slots[s]=np.argwhere(np.lib.stride_tricks.sliding_window_view(free,(s,s)).all((-2,-1)))[:,::-1]
    order=sorted(rng.permutation(len(inventory)),key=lambda i:
                 (trap(inventory[i][0]),-width[inventory[i][0]],inventory[i][0] not in CORE))
    rows=walls.copy()
    centers=[]
    anchors=[]
    for i in order:
        k,lv,mode=inventory[i]
        s=width[k]
        p=slots[s]
        if not len(p):
            return None
        ids=rng.choice(len(p),min(32,len(p)),replace=False)
        q=p[ids]+s/2
        x,y=q.astype(int).T
        val=rng.gumbel(size=len(q))
        if centers:
            d=cdist(q,centers).min(1)
            val-=np.abs(d-(3 if trap(k) else s+1.7))*.48
        if k in CORE or k=='District Hall':
            val+=.12*depth[y,x]
            if k in CORE and anchors:
                dist=cdist(q,anchors).min(1)
                val+=np.clip((dist-10)*2,-5,0)+2*((dist>10)&(dist<=11))
        x,y=map(int,p[ids[val.argmax()]])
        rows.append([k,x,y,lv,mode])
        if not trap(k):
            centers.append((x+s/2,y+s/2))
            if k in CORE:
                anchors.append(centers[-1])
        for size,ps in slots.items():
            slots[size]=ps[(ps[:,0]+size<=x)|(ps[:,0]>=x+s)|(ps[:,1]+size<=y)|(ps[:,1]>=y+s)]
    return dict(district=c['district'],items=rows)


def evaluate(c,cat,w):
    p=points([i for i in c['items'] if i[0] in CORE],cat)
    d=cdist(p,p)[np.triu_indices(len(p),1)]
    return [float(score(c,cat,w,0).mean()),*unseen(c,cat)[:,0].tolist(),int(sum(d<=10))]


def job(args):
    name,c,cat,w,seed=args
    rng=np.random.default_rng([210,seed])
    initial=generate(c,cat,rng)
    if initial is None:
        return dict(name=name,seed=seed,failed=True)
    ref=metrics(initial,cat,Board(initial,cat))
    candidate=tune(initial,cat,w,ref,rng,Guided('flex',initial,cat))
    assert (metrics(candidate,cat,Board(candidate,cat))<=ref).all()
    assert sorted(i for i in candidate['items'] if i[0]=='Wall')==sorted(i for i in c['items'] if i[0]=='Wall')
    assert Counter((k,l,m) for k,x,y,l,m in candidate['items'])==Counter((k,l,m) for k,x,y,l,m in c['items'])
    return dict(name=name,seed=seed,initial=evaluate(initial,cat,w),final=evaluate(candidate,cat,w),candidate=candidate)


def main(deck,hof,table,freeze,out):
    live=load_archive(hof)
    old={signature(c) for c in json.loads(Path(deck).read_bytes())['cards'].values()}
    cat=catalog(table)
    w=json.loads(next(l[7:] for l in Path(freeze).read_text().splitlines() if l.startswith('frozen ')))
    tasks=[(n,c,cat,w,s) for n,c in sorted(live.items()) if signature(c) in old for s in range(6)]
    assert len(tasks)==654
    with Pool(6) as pool,open(out,'x') as dest:
        for r in pool.imap(job,tasks):
            print(json.dumps(r),file=dest,flush=True)


if __name__=='__main__':
    main(*sys.argv[1:])
