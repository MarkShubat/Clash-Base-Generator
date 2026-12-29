"""Exact baseline for shuffling stationary guns of equal size."""
from collections import Counter
import json
from math import comb
from pathlib import Path
import sys
import numpy as np
from scipy.spatial.distance import cdist
from shuffle_a3 import gun, t


def exact(board):
    items = [i for i in t.items(board) if i['key']!='Wall'
             and t.CAT[i['key']]['kind']!='trap' and gun(i)]
    keys = np.array([i['key'] for i in items])
    sizes = [t.size(i) for i in items]
    centers = np.array([t.pos(i) for i in items])+np.array(sizes)/2
    dist = cdist(centers, centers)
    np.fill_diagonal(dist, np.inf)
    result = {}
    for r in (4,7,10,14):
        near = dist<=r
        actual, expected = [], []
        for k,m in Counter(keys).items():
            group = [s==sizes[list(keys).index(k)] for s in sizes]
            n = sum(group)
            actual.append(near[:,keys==k].any(1).mean())
            # Chance that all m copies miss the q neighboring eligible slots.
            expected.append(np.mean([1-comb(n-int(q),m)/comb(n,m)
                                     for q in near[:,group].sum(1)]))
            if k=='Cannon':
                def rate(mask):
                    count = sum(mask)
                    return near[mask][:,mask].sum()/(count*(count-1))
                result['spread'+str(r)] = 100*(rate(group)-rate(keys==k))
        result['variety'+str(r)] = 100*(np.mean(actual)-np.mean(expected))
    return result


if __name__=='__main__':
    rows = {}
    for p in map(Path,sys.argv[1:]):
        b = json.loads(p.read_bytes())
        s = next(s for s,bid in t.IDS.items() if bid==b['board']['id'])
        assert t.valid(s,b)
        rows[p.stem] = (s,exact(b))
    districts = sorted({s for s,_ in rows.values()})
    print(districts)
    for k in next(iter(rows.values()))[1]:
        diffs = [[x[k]-y[k] for a,(u,x) in rows.items() for b,(v,y) in rows.items()
                  if s==u==v and '_tournament_' in a and '_internet_' in b] for s in districts]
        assert np.shape(diffs)==(8,6)
        d = np.round(diffs,9)
        print(k,(d>0).sum(),(d==0).sum(),d.mean().round(3),d.mean(1).round(3))
    for name,(_,v) in rows.items():
        print(name,*(round(v[k],3) for k in ('variety7','variety10','variety14','spread10')))
