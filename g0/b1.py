"""python g0/b1.py docs/G0-A6.csv OUTPUT_DIR. Requires numpy, pandas, scipy."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit

BASE = 'D C W T V dV dT P G L'.split()
ALL = BASE + ['Z','F']
GROUPS = {'neighbors':['C','V','dV','G'], 'traps':['T','dT'],
          'zone_related':['D','T','dT'], 'terrain':['W','L']}


def pairs(df, kinds=('tournament',)):
    a = df.index[df.kind.isin(kinds)].to_numpy()
    b = df.index[df.kind.eq('internet')].to_numpy()
    return np.repeat(a,len(b)),np.tile(b,len(a))


def fit(x, splits, reg):
    diff = np.vstack([x[a]-x[b] for a,b in splits])
    w = np.concatenate([np.full(len(a),1/len(a)/len(splits)) for a,b in splits])
    scale = np.sqrt(w @ (diff**2))
    scale[scale < 1e-10] = 1
    z = diff/scale
    def loss(coef):
        v = z@coef
        return (w@np.logaddexp(0,-v)+reg*(coef@coef),
                -z.T@(w*expit(-v))+2*reg*coef)
    r = minimize(loss,np.zeros(x.shape[1]),jac=True,method='L-BFGS-B',
                 options={'gtol':1e-10,'ftol':1e-13})
    if not r.success:
        raise RuntimeError(r.message)
    return r.x, r.x/scale


def run(df,out):
    assert len(df)==df.id.nunique()==110
    assert not df[ALL].isna().any().any()
    groups = dict(list(df.groupby('district')))
    data = df[df.kind.isin(['internet','tournament'])]
    assert len(data)==84
    ranks = data.groupby('district')[ALL].rank()
    ranks = ranks.groupby(data.district).transform(lambda x:(x-x.mean())/x.std(ddof=0))
    corr = ranks.fillna(0).corr()
    corr.to_csv(out/'corr.csv',float_format='%.4f')
    splits = {s:pairs(g) for s,g in groups.items()}
    other = {s:pairs(g,('gep','yp','itzu')) for s,g in groups.items()}
    assert sum(len(a) for a,b in splits.values())==195
    def predict(cols, reg=.05):
        x = df[cols].to_numpy(float)
        pred = np.full(len(df),np.nan)
        weights,raw = {},{}
        for s,g in groups.items():
            train = [v for k,v in splits.items() if k!=s]
            assert set(np.concatenate([np.r_[a,b] for a,b in train])).isdisjoint(g.index)
            weights[s],raw[s] = fit(x,train,reg)
            pred[g.index] = x[g.index]@raw[s]
        assert np.isfinite(pred).all()
        return pred, pd.DataFrame(weights,index=cols).T,raw

    def wins(p,parts=splits):
        return np.array([int((p[a]>p[b]).sum()) for a,b in parts.values()])
    primary,coef,raw = predict(BASE)
    coef.to_csv(out/'weights.csv',float_format='%.6f')
    # Final fit for future layouts only. Never substitute it for held-out scores.
    _,final = fit(df[BASE].to_numpy(float),list(splits.values()),.05)
    pd.Series(final,index=BASE,name='weight').to_csv(out/'future.csv')
    credit = pd.DataFrame(index=df.index,columns=BASE,dtype=float)
    for s,g in groups.items():
        comp = g[BASE].to_numpy()*raw[s]
        credit.loc[g.index] = comp-comp[g.kind.eq('tournament')].mean(0)
        np.testing.assert_allclose(credit.loc[g.index].sum(axis=1),primary[g.index]-primary[g[g.kind.eq('tournament')].index].mean(),atol=1e-10)
    credit.index = df.name
    credit.to_csv(out/'contrib.csv',float_format='%.5f')
    models = {k:df[k].to_numpy() for k in ['Full','noF','P','Z','F']}
    models['ML'] = primary
    for label,cols in [('ML+Z',BASE+['Z']),('ML+F',BASE+['F']),('ML+ZF',ALL),
                       ('static',[k for k in BASE if k not in GROUPS['zone_related']])]:
        models[label] = predict(cols)[0]
    for label,reg in [('weakL2',.005),('strongL2',.5)]:
        models[label]=predict(BASE,reg)[0]
    for label,cols in [('Full-Z',['Z']),('Full-ZF',['Z','F'])]:
        models[label] = (10*df.Full-df[cols].sum(axis=1)).to_numpy()/(10-len(cols))

    # Exploratory after looking at the primary results.
    models['compact'] = predict(['P','dT','L','D','dV'])[0]
    a,b = map(np.concatenate,zip(*splits.values()))
    fresh = df.status.eq('new').to_numpy()
    results = []
    for name,p in models.items():
        ok = p[a]>p[b]
        counts = wins(p)
        results.append(dict(model=name,all195=ok.sum(),ties=(p[a]==p[b]).sum(),
            either147=ok[fresh[a]|fresh[b]].sum(),both19=ok[fresh[a]&fresh[b]].sum(),
            external127=wins(p,other).sum(),macro=round(100*np.mean(counts/[len(x) for x,y in splits.values()]),2),
            **dict(zip(groups,counts))))
    summary = pd.DataFrame(results).set_index('model')
    assert summary.loc['Full','all195']==177
    print(summary.to_string())
    summary.to_csv(out/'comparison.csv')

    # Shuffle whole rows within test district, preserving all repeated pair memberships.
    rng = np.random.default_rng(20261230)
    permutations = {s:np.array([rng.permutation(np.union1d(i,j)) for _ in range(1000)])
                    for s,(i,j) in splits.items()}
    imp = []
    for key,cols in {**{k:[k] for k in BASE},**GROUPS}.items():
        reduced = predict([k for k in BASE if k not in cols])[0]
        perm = np.zeros(1000)
        for s,(i,j) in splits.items():
            subset = np.union1d(i,j)
            part = df[cols].to_numpy()@np.array([raw[s][BASE.index(c)] for c in cols])
            perturbed = (primary-part)[subset]+part[permutations[s]]
            left,right = np.searchsorted(subset,i),np.searchsorted(subset,j)
            perm += (perturbed[:,left]>perturbed[:,right]).sum(1)
        diff = wins(primary)-wins(reduced)
        imp.append(dict(feature=key,coef=coef[key].mean() if key in BASE else np.nan,
                        positive=(coef[key]>0).sum() if key in BASE else np.nan,
                        perm_pp=(wins(primary).sum()-perm.mean())*100/195,
                        drop_pairs=diff.sum(),helped=(diff>0).sum(),hurt=(diff<0).sum()))
    importance = pd.DataFrame(imp).set_index('feature')
    print(importance.round(3))
    importance.to_csv(out/'importance.csv',float_format='%.4f')
    r = df[['name','id','kind','district','status']].copy()
    for name,p in models.items():
        r[name] = p
        r[name+'_rank'] = r.groupby('district')[name].rank(ascending=False,method='min')
        r[name+'_opposite'] = np.zeros(len(df),int)
        bad = p[a]<p[b]
        r[name+'_opposite'] = np.bincount(np.r_[a[bad],b[bad]],minlength=len(df))
    r.to_csv(out/'oof.csv',index=False,float_format='%.6f')
    c = corr.where(np.triu(np.ones(corr.shape),1).astype(bool)).stack()
    print(c.loc[c.abs().sort_values(ascending=False).index[:10]])
    print('flips',pd.crosstab(models['Full'][a]>models['Full'][b],primary[a]>primary[b]))
    print(r[r.ML_opposite>0].filter(regex='^name$|^(Full|ML|weakL2|strongL2)_opposite$').to_string(index=False))


if __name__=='__main__':
    path = Path(sys.argv[2])
    path.mkdir(exist_ok=True)
    run(pd.read_csv(sys.argv[1]),path)
