"""python g0/check_b32.py DECK JOURNAL. Only aggregate output."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit

from answers_b3 import read
from b1 import BASE, GROUPS, fit


def load(deck, journal):
    rows = read(json.loads(Path(deck).read_bytes()), journal)
    df = pd.read_csv('docs/G0-A6.csv', usecols=['id', 'district'] + BASE)
    ids = {k:i for i,k in enumerate(df.id)}
    pairs = [(ids[r['a'][:12]], ids[r['b'][:12]], r['preference'],
              r['role']=='train') for r in rows if r['role']!='repeat']
    a,b,y,t = np.array(pairs).T
    assert len(ids)==110 and len(set(zip(a,b)))==len(a)==184
    assert np.all(df.district.values[a]==df.district.values[b])
    assert (abs(y)==2).sum()==109 and (t & (y!=0)).sum()==146
    return df,a,b,y,t.astype(bool)


def partial(x, splits, target, strength):
    # Common scale for shared and district coefficients.
    d = np.vstack([x[i]-x[j] for i,j in splits])
    w = np.concatenate([np.full(len(i),1/len(i)/len(splits)) for i,j in splits])
    scale = np.sqrt(w @ (d**2))
    scale[scale<1e-10] = 1
    z = d/scale
    ix = np.repeat(np.arange(len(splits)), [len(i) for i,j in splits])
    def loss(v):
        c = v.reshape(len(splits)+1,-1)
        m = (z*(c[0]+strength*c[1+ix])).sum(1)
        grad = -z*(w*expit(-m))[:,None]
        g = np.zeros_like(c)
        g[0] = grad.sum(0)
        np.add.at(g,1+ix,strength*grad)
        return w@np.logaddexp(0,-m)+.05*(v@v),g.ravel()+.1*v
    r = minimize(loss,np.zeros((len(splits)+1)*x.shape[1]),jac=True,method='L-BFGS-B')
    assert r.success
    c = r.x.reshape(len(splits)+1,-1)
    return (c[0]+strength*c[target+1])/scale


def run(df,a,b,y,t):
    district = df.district.values[a]
    names = sorted(set(district))
    x = df[BASE].values
    train = t & (y!=0)
    win,lose = np.where(y>0,a,b),np.where(y>0,b,a)
    def blocks(mask):
        return [(win[m],lose[m]) for name in names if (m:=(mask & (district==name))).any()]
    def record(mask):
        return np.bincount(win[mask], minlength=len(df))-np.bincount(lose[mask], minlength=len(df))
    ranks = df.groupby('district')[BASE].rank(pct=True).values
    scores = []
    strong = []
    for omit in (False,True):
        use = np.array([f!='W' or not omit for f in BASE])
        weights = fit(x[:,use],blocks(train),.05)[1]
        print('frozen',dict(zip(np.array(BASE)[use].tolist(),weights.tolist())))
    for k,(i,j,name) in enumerate(zip(a,b,district)):
        keep = ~np.isin(a,[i,j]) & ~np.isin(b,[i,j])
        splits = blocks(train & keep)
        h = names.index(name)
        assert len(splits)==len(names)
        dx = x[i]-x[j]
        row = {}
        for key,subset in [('global',splits),('local',[splits[h]]),('transfer',blocks(train & (district!=name)))]:
            row[key] = dx@fit(x,subset,.05)[1]
        for s in (1,2):
            row['partial'+str(s)] = dx@partial(x,splits,h,s)
        for key,cols in {**GROUPS,**{f:[f] for f in BASE}}.items():
            use = ~np.isin(BASE,cols)
            row['no_'+key] = dx[use]@fit(x[:,use],splits,.05)[1]
        for suffix,mask in [('',np.ones(len(BASE),bool)),('_nw',np.array(BASE)!='W')]:
            xr = ranks[:,mask]
            row['rank'+suffix] = (xr[i]-xr[j])@fit(xr,splits,.05)[1]
            sel = blocks(train & keep & (abs(y)==2))
            row['clear'+suffix] = dx[mask]@fit(x[:,mask],sel,.05)[1]
            if suffix:
                row['local'+suffix] = dx[mask]@fit(x[:,mask],[splits[h]],.05)[1]
        # Other human votes only for slicing, never for prediction.
        u,v = sorted(record((np.arange(len(y))!=k)&(y!=0))[[i,j]])
        strong.append([u>=2, u>=1 and v>=2, u<=-2 and v>=2])
        row['slice'] = ('++' if u>0 else '+-' if v>0 and u<0 else
                        '+0' if v>0 else 'other')
        scores.append(row)
    out = pd.DataFrame(scores)
    clear,lean,tie = abs(y)==2,abs(y)==1,y==0
    for col in out.columns.drop('slice'):
        p = out[col].values
        ok = p*y>0
        print(col,*(ok[m].sum() for m in [clear,lean,~t]),
              *(ok[clear & (district==n)].sum() for n in names))
    print(names)
    for col in ['global','no_W','local_nw','rank_nw']:
        p = out[col].values
        ok = p*y>0
        for key,m in [(n,district==n) for n in names]+[(s,out['slice']==s) for s in ['++','+0','+-','other']]+[(f'strict{k}',m) for k,m in enumerate(np.array(strong).T)]+[(s,abs(p)>=s) for s in (0,1,2,3)]:
            print(col,key,*(f'{ok[m&c].sum()}/{(m&c).sum()}' for c in [clear,lean]),(m&tie).sum())
    # Infer wide gaps from two explicit preferences via a common opponent.
    adj = np.zeros((len(df),len(df)),int)
    adj[win[clear],lose[clear]] = 1
    paths = adj@adj
    seen = np.zeros_like(adj)
    seen[a,b] = seen[b,a] = 1
    for observed in (0,1):
        checks = []
        for i,j in zip(*np.where((paths>0)&(paths.T==0)&(seen==observed))):
            mask = train & ~np.isin(a,[i,j]) & ~np.isin(b,[i,j])
            ok = []
            for use in [np.ones(len(BASE),bool),np.array(BASE)!='W']:
                ok.append((x[i,use]-x[j,use])@fit(x[:,use],blocks(mask),.05)[1]>0)
            checks.append(ok+[adj[i,j],adj[j,i]])
        print('chains',observed,len(checks),np.sum(checks,axis=0))
    for m in (clear,lean,~tie):
        delta = ((out.no_W*y>0).astype(int)-(out['global']*y>0).astype(int))[m]
        print('gains/losses',sum(delta>0),sum(delta<0))
    z = df[BASE]-df.groupby('district')[BASE].transform('mean')
    print(z.corr().round(2))
    assert ((out['transfer']*y>0)&clear).sum()==93
    assert ((out['global']*y>0)&clear).sum()==94
    assert ((out['no_W']*y>0)&clear).sum()==96


if __name__=='__main__':
    run(*load(*sys.argv[1:]))
