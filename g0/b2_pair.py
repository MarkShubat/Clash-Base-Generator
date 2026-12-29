"""Exploratory matched pairwise loss for shallow trees. Run after b2.py."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.tree import DecisionTreeRegressor

from b2 import SMALL,BASE,pairs


def boost(x,splits,depth):
    a,b = map(np.concatenate,zip(*splits))
    w = np.concatenate([np.full(len(i),1/len(i)) for i,j in splits])
    ids = np.unique(np.r_[a,b])
    degree = np.bincount(np.r_[a,b],weights=np.tile(w,2),minlength=len(x))
    score = np.zeros(len(x))
    for step in range(80):
        p = expit(score[b]-score[a])
        grad = np.bincount(np.r_[a,b],weights=np.r_[w*p,-w*p],minlength=len(x))
        tree = DecisionTreeRegressor(max_depth=depth,min_samples_leaf=5,random_state=27)
        tree.fit(x[ids],grad[ids]/degree[ids],sample_weight=degree[ids])
        # Joint Newton update in leaf space accounts for pairs in the same leaf.
        leaves = np.eye(tree.tree_.node_count)[tree.apply(x)]
        z = leaves[a]-leaves[b]
        h = z.T@(z*(w*p*(1-p))[:,None])
        increment = np.linalg.solve(h+.05*np.eye(len(h)),z.T@(w*p))
        score += .05*(leaves@increment)
    return score


def main(path,out):
    df = pd.read_csv(path)
    groups = dict(list(df.groupby('district')))
    blocks = {s:pairs(g) for s,g in groups.items()}
    a,b = map(np.concatenate,zip(*blocks.values()))
    u,v = map(np.concatenate,zip(*(pairs(g,('gep','yp','itzu')) for g in groups.values())))
    new = df.status.eq('new').to_numpy()
    res = pd.read_csv(out/'oof.csv')
    assert res.name.equals(df.name)
    tab = []
    for depth in [1,2]:
        for cols in (BASE,SMALL):
            name = f'RankGB{len(cols)}d{depth}'
            x = df[cols].to_numpy()
            pred = np.full(len(df),np.nan)
            for s,g in groups.items():
                train = [z for t,z in blocks.items() if s!=t]
                assert set(g.index).isdisjoint(np.concatenate([np.r_[i,j] for i,j in train]))
                pred[g.index] = boost(x,train,depth)[g.index]
            assert np.isfinite(pred).all()
            res[name] = pred
            ok = pred[a]>pred[b]
            tab.append(dict(model=name,wins=sum(ok),ties=sum(pred[a]==pred[b]),
                    extra147=sum(ok[new[a]|new[b]]),both19=sum(ok[new[a]&new[b]]),
                    external127=sum(pred[u]>pred[v]),**{s:sum(pred[i]>pred[j]) for s,(i,j) in blocks.items()}))
    print(pd.DataFrame(tab).to_string(index=False))
    pd.DataFrame(tab).to_csv(out/'rankgb.csv',index=False)
    res[['name']+[r['model'] for r in tab]].to_csv(out/'rankgb_oof.csv',index=False)
    for k in ['Pair10','Square10','ET5','RankGB10d2']:
        base = res.B1.values[a]>res.B1.values[b]
        test = res[k].values[a]>res[k].values[b]
        print(k,'vs B1',sum(test & ~base),sum(~test & base))


if __name__=='__main__':
    main(sys.argv[1],Path(sys.argv[2]))
