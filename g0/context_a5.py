"""Static local tests. Use R27.6 and E5 catalog as in A1."""
import json
import sys
from pathlib import Path
from itertools import combinations, product

import numpy as np
from scipy.ndimage import distance_transform_edt
from coverage_a1 import maps, stats, X, Y
from breach_a5 import paths
from pilot import t


def bushes(board, slug, layers):
    grid = json.loads(Path(f'trainer/district_topologies/{slug}_topology.json').read_bytes())
    bush = np.array(grid['map']['cells'])=='impassable_bush'
    if not bush.any():
        return
    dist = distance_transform_edt(~bush)
    sites = [[50*y+x for x,y in t.cells(i)] for i in t.items(board)
             if i['key']!='Wall' and t.CAT[i['key']]['kind']!='trap']
    def nearest(v):
        return np.array([v.ravel()[s].min() for s in sites])
    wall = layers['walls']
    reach = {}
    for mode, mask in [('without',layers['walk']|bush),('with',layers['walk'])]:
        for j,d in enumerate(paths(mask,wall,layers['start'])):
            reach[mode,j] = nearest(d)
    change = []
    for j in [0,1]:
        a,b = reach['without',j],reach['with',j]
        assert np.all(a<=b)
        change.append([int(((b>=a+k)&np.isfinite(a)).sum()) for k in [1,5,10]])
    return dict(walls=[int((dist[wall]<=k).sum()) for k in [1,3,5]],
                sites=[int((nearest(dist)<=k).sum()) for k in [1,3,5]],
                total=[int(wall.sum()),len(sites)],affected=change)


def air(board,layers):
    groups = []
    individual = []
    for key in ('Mine','Mega Mine'):
        items = [i for i in t.items(board) if i['key']==key]
        chosen = [j for j,i in enumerate(items) if i.get('mode')=='air']
        if not chosen:
            continue
        masks = []
        for i in items:
            x,y = np.array(t.pos(i))+np.array(t.size(i))/2
            radius = float(stats('traps',key,i['level'])['TriggerRadius'])/100
            masks.append(np.hypot(X-x,Y-y)<=radius)
        masks = np.array(masks)
        for j in chosen:
            individual.append((key,t.pos(items[j]),masks[j],masks))
        variants = [masks[list(ids)].any(0) for ids in combinations(range(len(items)),len(chosen))]
        groups.append((masks[chosen].any(0),variants))
    if not groups:
        return
    actual = np.logical_or.reduce([x[0] for x in groups])
    alternatives = [np.logical_or.reduce(p) for p in product(*(x[1] for x in groups))]
    fields = dict(sources=sum(layers['air_'+k] for k in ('direct','chain','pierce','heavy','area')),
                  splash=layers['air_splash'])
    result = dict(n=len(alternatives))
    for k,field in fields.items():
        val = field[actual].mean()
        values = np.array([field[m].mean() for m in alternatives])
        result[k] = [round(float(x),3) for x in (val,values.mean(),val-values.mean())]
    result['individual'] = []
    for key,xy,mask,masks in individual:
        row = dict(key=key,xy=xy)
        for k,field in fields.items():
            row[k] = round(float(field[mask].mean()-np.mean([field[m].mean() for m in masks])),3)
        result['individual'].append(row)
    return result


if __name__=='__main__':
    for path in map(Path,sys.argv[1:]):
        b = json.loads(path.read_bytes())
        s = next(s for s,bid in t.IDS.items() if bid==b['board']['id'])
        assert t.valid(s,b)
        layers,_ = maps(b,s)
        print(json.dumps(dict(file=path.stem,bush=bushes(b,s,layers),air=air(b,layers)),allow_nan=False))
