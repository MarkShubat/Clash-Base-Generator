"""Nested district validation. Run from repository root with B3 deck and journal."""
import json
import sys
from functools import lru_cache
from itertools import product
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from check_b34 import BASE, geometry, human, load, profile, rank

# Each tuple specifies penalty, pattern block, functional group + wall
# multiplier, strength of quadratic terms relative to the linear terms.
GRID = list(product((.01, .05, .2), (.5, 1., 2.), (.5, 1., 2.), (0., .5, 1.)))


def features(df, deck):
    cards = {k[:12]:v for k,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    grids = {n:np.array(json.loads(Path('district_topologies',n+'_topology.json').read_bytes())['map']['cells'])
             for n in set(df.district)}
    rows = [profile(cards[i]['items'],grids[n]) for i,n in zip(df.id,df.district)]
    p,m,_,_,f,_ = map(np.array,zip(*rows))
    g = np.array([geometry(cards[i]['items'])[3:] for i in df.id])
    shares = p.copy()
    for ix in ([0,3],[1,4,6],[2,5,7]):
        shares[:,ix] /= np.maximum(1,p[:,ix].sum(1,keepdims=True))
    near = p[:,[0,1,3,4]].sum(1,keepdims=True)
    base = df[[k for k in BASE if k!='W']].values
    return base,p,m,g,f,shares,near


def solve(x, win, lose, group, config, blocks):
    reg, pattern, spatial, quad = config
    w = 1. / np.bincount(group)[group]
    w /= w.sum()
    mult = np.choose(blocks,[1.,pattern,spatial])
    if quad:
        center = w @ ((x[win]+x[lose])/2)
        x = np.column_stack([x,(x-center)**2])
        mult = np.r_[mult,mult*quad]
    diff = x[win]-x[lose]
    scale = np.sqrt(w @ (diff**2))
    factor = mult/np.where(scale<1e-10,1.,scale)
    z = diff*factor
    def loss(c):
        v = z@c
        return w@np.logaddexp(0,-v)+reg*(c@c), -z.T@(w*expit(-v))+2*reg*c
    res = minimize(loss,np.zeros(x.shape[1]),jac=True,method='L-BFGS-B',
                   options={'gtol':1e-10,'ftol':1e-13})
    if not res.success:
        raise RuntimeError(res.message)
    return x@(factor*res.x)


def run(deck,journal):
    df,a,b,y,t = load(deck,journal)
    names,dn = np.unique(df.district.values,return_inverse=True)
    assert len(names)==8 and np.all(dn[a]==dn[b])
    d = dn[a]
    districts = tuple(range(8))
    win,lose = np.where(y>0,a,b),np.where(y>0,b,a)
    train = t & (y!=0)
    base,p,m,g,f,s,near = features(df,deck)
    ref = {'base':base, 'pairs':np.c_[base,p], 'mixed_front':np.c_[base,g,m,f],
           'groups_shares':np.c_[base,g,near,s,f]}
    x = np.c_[base,p,m,g,f]
    blocks = np.repeat([0,1,2],[base.shape[1],p.shape[1]+m.shape[1],g.shape[1]+f.shape[1]])
    @lru_cache(None)
    def predict(excluded, config, key='grid'):
        keep = train & ~np.isin(d,excluded)
        assert not np.isin(dn[np.r_[a[keep],b[keep]]],excluded).any()
        matrix = x if key=='grid' else ref[key]
        return solve(matrix,win[keep],lose[keep],d[keep],config,
                     blocks if key=='grid' else np.zeros(matrix.shape[1],int))
    def select(outer):
        def risk(config):
            losses,errors = [],[]
            for j in districts:
                if j in outer:
                    continue
                score = predict(tuple(sorted(outer+(j,))),config)
                test = train & (d==j)
                errors.append(np.mean(score[win[test]]<=score[lose[test]]))
                losses.append(np.logaddexp(0,score[lose[test]]-score[win[test]]).mean())
            return np.mean(losses),np.mean(errors)
        risks = {c:risk(c) for c in GRID}
        selected = {key:min((c for c in GRID if allowed(c)),key=risks.get)
                for key,allowed in [('linear',lambda c:c[3]==0),
                                    ('quadratic',lambda c:c[3]>0),
                                    ('auto',lambda c:True)]}
        selected['accuracy'] = min(GRID,key=lambda c:risks[c][::-1])
        return selected
    fixed = (.05,1.,1.,0.)
    scores = {k:np.zeros(len(df)) for k in [*ref,'mean','fixed','linear','quadratic','auto','accuracy']}
    h = np.zeros(len(df),int)
    for j in districts:
        selected = select((j,))
        print(names[j],selected)
        ix = dn==j
        h[ix] = human(np.flatnonzero(ix),a,b,y,d==j)
        for key in ref:
            scores[key][ix] = predict((j,),fixed,key)[ix]
        scores['mean'][ix] = np.mean([scores[k][ix] for k in ref if k!='base'],axis=0)
        for key,c in dict(fixed=fixed,**selected).items():
            scores[key][ix] = predict((j,),c)[ix]
    print('full selection',select(()))
    clear = abs(y)==2
    for key,score in scores.items():
        r = np.zeros(len(df),int)
        for j in districts:
            r[dn==j] = rank(score[dn==j])
        ok = score[win]>score[lose]
        ok &= y!=0
        boundary = clear & ((r[a]<=5)!=(r[b]<=5))
        ll = np.logaddexp(0,score[lose]-score[win])
        macro = np.mean([ll[(d==j)&(y!=0)].mean() for j in districts])
        print(key,*(int(v.sum()) for v in [clear&ok,ok,ok&~t,(r<=5)&(h<=5),
              (r<=5)&(h>10),(r<=9)&(h<=5),boundary&ok,boundary]),round(macro,4))
        print('district',*[int((ok&(d==j)).sum()) for j in districts])
        if key in ref:
            assert (int((ok&clear).sum()),int(ok.sum()))==dict(
                base=(95,132),pairs=(100,141),mixed_front=(102,139),groups_shares=(102,137))[key]
    if '--freeze' in sys.argv:
        # Local deployment coefficients only. No rows, IDs, answers or names of bases.
        models = {}
        for key,matrix in ref.items():
            idx = np.flatnonzero(train)
            # Score unit feature vectors with the exact same fitted coefficients.
            xt = np.vstack([matrix,np.eye(matrix.shape[1])])
            values = solve(xt,win[idx],lose[idx],d[idx],fixed,np.zeros(matrix.shape[1],int))
            beta = values[len(df):]
            assert np.allclose(matrix@beta,values[:len(df)])
            models[key] = beta.tolist()
        print('frozen',json.dumps(models,sort_keys=True))
    votes = np.array([scores[k][a]>scores[k][b] for k in ref if k!='base'])
    agree = (votes==votes[0]).all(axis=0)
    for ix in [agree,~agree]:
        ok = (scores['mean'][a]-scores['mean'][b])*y>0
        print('agreement',*[int((ix&v).sum()) for v in [clear&ok,clear,ok,y!=0,y==0]])


if __name__=='__main__':
    run(*sys.argv[1:3])
