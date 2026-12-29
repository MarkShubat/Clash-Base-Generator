"""G0-A2. Run as pilot.py with E5_catalog.zip in cwd."""
import json
import sys
from pathlib import Path
import numpy as np
from scipy.spatial.distance import cdist
from coverage_a1 import HEAVY, SPECIAL, stats
from pilot import measure, t


def graph(board):
    items = [i for i in t.items(board)
             if i['key'] != 'Wall' and t.CAT[i['key']]['kind'] != 'trap']
    keys = np.array([i['key'] for i in items])
    pos = np.array([t.pos(i) for i in items]) + np.array([t.size(i) for i in items])/2
    dist = cdist(pos, pos)
    np.fill_diagonal(dist, np.inf)
    rows = [stats('buildings', i['key'], i['level']) for i in items]
    guns = np.array(['AttackRange' in r and k not in SPECIAL and
                     'DefenceTroopCharacter' not in r for k,r in zip(keys, rows)])
    heavy = np.isin(keys, list(HEAVY))
    aux = guns & ~heavy
    names, codes = np.unique(keys, return_inverse=True)
    a,b = np.triu_indices(len(keys), 1)
    pairs = np.sort(np.stack([codes[a], codes[b]]), axis=0)
    ids = pairs[0]*len(names)+pairs[1]
    total = np.bincount(ids)
    labels = {int(i): names[i//len(names)]+'|'+names[i%len(names)] for i in np.flatnonzero(total)}
    masks = []
    for mode in ('Ground','Air'):
        masks.append(np.array([
                               (d >= float(r.get('MinAttackRange',0))/100) &
                               (d <= float(r['AttackRange'])/100)
                               if g and r.get(mode+'Targets') == 'TRUE' else np.zeros_like(d,bool)
                               for g,r,d in zip(guns,rows,dist)]))
    result = {}
    for radius in (4,7,10,14):
        near = dist <= radius
        counts = np.bincount(ids[near[a,b]], minlength=len(total))
        assert counts.sum()*2 == near.sum()
        pair_rates = {label: counts[i]/total[i] for i,label in labels.items()}
        kinds = np.array([near[:,guns & (keys == k)].any(1) for k in np.unique(keys[guns])])
        degree = near[guns][:,guns].sum(1)
        support = np.minimum(degree/8,1)
        mutual = [np.minimum((m & m.T & near).sum(1)[guns]/8,1).mean() for m in masks]
        f = dict(density=support.mean(), weak=np.sort(support)[:int(np.ceil(len(degree)/4))].mean(),
                 variety=kinds[:,guns].mean(), mutual=np.mean(mutual))
        if heavy.any():
            f['mix'] = np.minimum(near[heavy][:,aux].sum(1)/8,1).mean()
        f['graph'] = np.mean(list(f.values()))
        result[radius] = dict(features={k:100*v for k,v in f.items()}, pairs=pair_rates)
    return result


if __name__ == '__main__':
    for path in map(Path,sys.argv[1:]):
        row = measure(path)
        row['radii'] = graph(json.loads(path.read_bytes()))
        print(json.dumps(row,allow_nan=False))
