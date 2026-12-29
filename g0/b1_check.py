"""python g0/b1_check.py docs/G0-A6.csv docs/b1"""
from b1 import BASE,fit,pairs
from itertools import product
from pathlib import Path
import sys
import pandas as pd
import numpy as np

df = pd.read_csv(sys.argv[1])
out = Path(sys.argv[2])
pred = pd.read_csv(out/'oof.csv')
assert (df.name==pred.name).all()
groups = dict(list(df.groupby('district')))
w = pd.read_csv(out/'future.csv',index_col=0).weight
train = [pairs(g) for g in groups.values()]
x = df[BASE].to_numpy()
np.testing.assert_allclose(w.loc[BASE],fit(x,train,.05)[1])
for s,g in groups.items():
    _,raw = fit(x,[p for k,p in zip(groups,train) if k!=s],.05)
    np.testing.assert_allclose(x[g.index]@raw,pred.ML[g.index],atol=1e-6)
summary = pd.read_csv(out/'comparison.csv',index_col=0)
gap = (summary.loc['ML',list(groups)]-summary.loc['Full',list(groups)]).to_numpy()
signs = np.array(list(product((-1,1),repeat=len(groups))))
print('District gaps and descriptive two-sided sign-flip p',gap,np.mean(abs(signs@gap)>=abs(gap.sum())))
# Train on pilot districts only. Their feature definitions have been explored on the pilot.
for omit in (False,True):
    scores = np.zeros(len(df))
    for s,g in groups.items():
        old=[pairs(h[h.status.eq('pilot')]) for k,h in groups.items() if not omit or s!=k]
        _,raw = fit(x,old,.05)
        scores[g.index] = x[g.index]@raw
    a,b = map(np.concatenate,zip(*train))
    fresh = df.status.eq('new').to_numpy()
    ok = scores[a]>scores[b]
    print('Pilot fit, district excluded',omit,ok[fresh[a]|fresh[b]].sum(),ok[fresh[a]&fresh[b]].sum())
