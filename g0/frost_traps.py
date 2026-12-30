"""Static audit. See docs/G12.md for input order and limitations."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist

from check_b35 import features, load, solve
from check_b36 import Board, catalog
from check_b4 import load_archive, signature
from g11 import KEY

TRAPS = ('Mine','Mega Mine','Log Trap','Zap Trap')
POINTS = np.indices((50,50)).reshape(2,-1).T + .5


def audit(card, cat, radius=5, proximity=6):
    board = Board(card,cat)
    keys = np.isin(board.key,KEY)
    xy = board.xy[:len(keys)]
    hit = cdist(POINTS,xy) <= radius
    count = hit[:,keys].sum(1)
    out = dict(maxkey=count.max(), multi=(count>=2).sum(), guns=hit.sum(1).max())
    for k in KEY:
        out[k] = (hit[:,board.key==k].sum(1)>=2).sum()
    # Exact expected key count under uniform permutations within size classes.
    expected = np.array([keys[board.size==s].mean() for s in board.size])
    for k in TRAPS:
        traps = [[x+cat[0][t]/2,y+cat[0][t]/2] for t,x,y,_,_ in card['items'] if k==t]
        if not traps:
            out[k] = np.nan
            continue
        near = cdist(traps,xy)<=proximity
        out[k] = (near@(keys.astype(float)-expected)).mean()
    return out


def main(deck,journal,table,hof,pilot):
    cat = catalog(table)
    active = load_archive(hof)
    live = pd.DataFrame({n:audit(c,cat) for n,c in active.items()}).T
    print('active',len(live))
    for k in KEY:
        print(k,(live[k]>0).sum(),sum(sum(i[0]==k for i in c['items'])>=2 for c in active.values()))
    print(live[list(TRAPS)].agg(['count','mean','median']))
    df,a,b,y,t = load(deck,journal)
    old = {k[:12]:v for k,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    valid = set(map(signature,active.values()))
    mask = np.array([signature(old[i]) in valid for i in df.id])
    keep = mask[a]&mask[b]&(y!=0)
    w,l = np.where(y>0,a,b),np.where(y>0,b,a)
    base,p,m,g,f,*_ = features(df,deck)
    x = np.c_[base,p,m,g,f]
    district = np.unique(df.district,return_inverse=True)[1]
    group = district[a]
    def evaluate(label,matrix):
        score = np.zeros(len(df))
        for d in np.unique(group):
            train = keep&t&(group!=d)
            s = solve(matrix,w[train],l[train],group[train],(.05,1.,1.,0.),np.zeros(matrix.shape[1],int))
            score[district==d] = s[district==d]
        margin = score[w]-score[l]
        if label in ("base","traps"):
            print(label,[(j,int(((margin>0)&keep&(group==j)).sum())) for j in np.unique(group)])
        print(label,[(int((margin[ix]>0).sum()),int(ix.sum()),round(np.logaddexp(0,-margin[ix]).mean(),4))
                     for ix in [keep,keep&(abs(y)==2),keep&~t]])
    print('matched',mask.sum())
    evaluate('base',x)
    for r in [4.5,5,5.5]:
        z = pd.DataFrame([audit(old[i],cat,r) for i in df.id]).fillna(0)
        frost = z.iloc[:,:3+len(KEY)].values
        traps = z[list(TRAPS)].values
        evaluate(str(r),np.c_[x,frost])
        if r==5:
            evaluate('traps',np.c_[x,traps])
            for distance in (4,5,7,8):
                q = pd.DataFrame([audit(old[i],cat,5,distance) for i in df.id]).fillna(0)
                evaluate("distance "+str(distance),np.c_[x,q[list(TRAPS)].values])
            evaluate('both',np.c_[x,frost,traps])
            delta = (z.values[w]-z.values[l])[keep]
            print(pd.DataFrame([np.sum(delta< -1e-9,0),np.sum(delta>1e-9,0)],columns=z.columns).T)
    before,after = [],[]
    for row in map(json.loads,Path(pilot).read_text().splitlines()):
        c = old[row['id']]
        if signature(c)!=signature(active[row['name']]):
            continue
        candidate = row['flex']['candidate']
        for k in (*TRAPS,'Wall'):
            assert sorted(i for i in c['items'] if i[0]==k)==sorted(i for i in candidate['items'] if i[0]==k)
        before.append(audit(c,cat))
        after.append(audit(candidate,cat))
        if before[-1]['Inferno Tower']!=after[-1]['Inferno Tower']:
            print(row['name'],before[-1]['Inferno Tower'],after[-1]['Inferno Tower'])
    u,v = pd.DataFrame(before),pd.DataFrame(after)
    print(pd.DataFrame({'before':u.mean(),'after':v.mean(),'more':(v>u+1e-9).sum(),'less':(v<u-1e-9).sum()}))


if __name__=='__main__':
    main(*sys.argv[1:])
