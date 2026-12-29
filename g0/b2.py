"""python g0/b2.py docs/G0-A6.csv docs/b1/oof.csv out"""
import sys
from pathlib import Path
from itertools import combinations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.ensemble import ExtraTreesClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

from b1 import BASE,fit,pairs

SMALL = ['P','dT','L','D','dV']
SEEDS = (27,110,195)


def nonlinear(x,small,splits,cross):
    extra = [small**2]
    if cross:
        extra.append(np.column_stack([small[:,i]*small[:,j]
                                      for i,j in combinations(range(small.shape[1]),2)]))
    features = np.column_stack([x,*extra])
    diffs = np.vstack([features[a]-features[b] for a,b in splits])
    w = np.concatenate([np.full(len(a),1/len(a)/len(splits)) for a,b in splits])
    rms = np.sqrt(w @ (diffs**2))
    rms[rms<1e-10] = 1.
    rms[x.shape[1]:] *= 2
    z = diffs/rms
    def loss(beta):
        y = z@beta
        return w@np.logaddexp(0.,-y)+.05*(beta@beta), -z.T@(w*expit(-y))+.1*beta
    fit_result = minimize(loss,np.zeros(z.shape[1]),jac=True,method='L-BFGS-B',
                          options={'gtol':1e-10,'ftol':1e-13})
    assert fit_result.success
    return (features/rms)@fit_result.x


def run(df,ref,out):
    assert df.name.equals(ref.name) and df.id.equals(ref.id)
    assert len(df)==df.id.nunique()==110
    districts = dict(list(df.groupby('district')))
    blocks = {s:pairs(g) for s,g in districts.items()}
    a,b = map(np.concatenate,zip(*blocks.values()))
    u,v = map(np.concatenate,zip(*(pairs(g,('yp','gep','itzu')) for g in districts.values())))
    assert (len(a),len(u))==(195,127)
    new = df.status.eq('new').to_numpy()
    results = ref[['name','id','district','kind','status','Full','P','ML','compact']].copy()
    results.rename(columns={'ML':'B1','compact':'B1Small'},inplace=True)
    y = df.kind.eq('tournament').to_numpy().astype(int)
    for district,g in districts.items():
        train = [ij for s,ij in blocks.items() if s!=district]
        idx = np.unique(np.concatenate([np.r_[i,j] for i,j in train]))
        test = g.index.to_numpy()
        assert not np.intersect1d(test,idx).size and len(train)==7
        weights = np.zeros(len(df))
        for i,j in train:
            for ids in (np.unique(i),np.unique(j)):
                weights[ids] = len(idx)/(2*len(train)*len(ids))
        assert np.isclose(weights.sum(),len(idx)) and np.all(weights[test]==0)
        def transform(cols):
            raw = df[cols].to_numpy(float)
            std = raw[idx].std(0)
            return (raw-raw[idx].mean(0))/np.where(std>1e-10,std,1.)
        small = transform(SMALL)
        for suffix,cols in [('10',BASE),('5',SMALL)]:
            raw = df[cols].to_numpy(float)
            baseline = 'B1' if suffix=='10' else 'B1Small'
            np.testing.assert_allclose(raw[test]@fit(raw,train,.05)[1],results.loc[test,baseline],atol=1e-6)
            x = transform(cols)
            for key,cross in [('Square',False),('Pair',True)]:
                results.loc[test,key+suffix] = nonlinear(x,small,train,cross)[test]
            def prob(model):
                model.fit(x[idx],y[idx],sample_weight=weights[idx])
                return model.predict_proba(x[test])[:,1]
            results.loc[test,'Logit'+suffix] = prob(LogisticRegression(C=1,max_iter=500,tol=1e-9))
            for key,cls,settings in [
                ('GB',GradientBoostingClassifier,dict(n_estimators=80,max_depth=2,
                         learning_rate=.05,min_samples_leaf=5)),
                ('ET',ExtraTreesClassifier,dict(n_estimators=400,max_depth=4,
                         min_samples_leaf=3,max_features='sqrt'))]:
                vals = []
                for seed in SEEDS:
                    vals.append(prob(cls(random_state=seed,**settings)))
                    results.loc[test,key+suffix+'_'+str(seed)] = vals[-1]
                results.loc[test,key+suffix] = np.mean(vals,axis=0)
    assert not results.isna().any().any()
    summary = []
    for k in results.columns[5:]:
        p = results[k].to_numpy()
        ok = p[a]>p[b]
        scores = {s:int(sum(p[i]>p[j])) for s,(i,j) in blocks.items()}
        summary.append(dict(model=k,wins=int(ok.sum()),ties=int((p[a]==p[b]).sum()),
                            macro=round(100*np.mean([scores[s]/len(i) for s,(i,j) in blocks.items()]),2),
                            extra147=int(ok[new[a]|new[b]].sum()),both19=int(ok[new[a]&new[b]].sum()),
                            newT27=int(ok[new[a]].sum()),external127=int(sum(p[u]>p[v])),**scores))
    tab = pd.DataFrame(summary).set_index('model')
    assert tab.loc['Full','wins']==177 and tab.loc['B1','wins']==179
    print(tab.to_string())
    tab.to_csv(out/'comparison.csv')
    results.to_csv(out/'oof.csv',index=False,float_format='%.12g')
    keys = ['B1','B1Small','Pair10','Pair5','GB10','GB5','ET10','ET5','Full']
    errors = pd.DataFrame(dict(tournament=df.name.values[a],internet=df.name.values[b]))
    for k in keys:
        pred = results[k].to_numpy()
        errors[k] = (pred[a]<pred[b]).astype(int)
    errors['count'] = errors[keys].sum(axis=1)
    errors.sort_values('count',ascending=False,kind='stable').to_csv(out/'pairs.csv',index=False)
    print(errors.nlargest(12,'count').to_string(index=False))


if __name__=='__main__':
    out = Path(sys.argv[3])
    out.mkdir(exist_ok=True)
    run(pd.read_csv(sys.argv[1]),pd.read_csv(sys.argv[2]),out)
