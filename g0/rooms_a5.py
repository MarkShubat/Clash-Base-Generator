"""Compartment geometry. Walls fixed, buildings traversable, four-way connectivity."""
from collections import Counter
import numpy as np
from scipy import ndimage as nd
from coverage_a1 import HEAVY
from pilot import t


def rooms(board,layers):
    start,land,wall = (layers[k] for k in ('start','walk','walls'))
    items = [i for i in t.items(board) if i['key']!='Wall' and t.CAT[i['key']]['kind']!='trap']
    keys = [i['key'] for i in items]
    sites = np.array([t.pos(i) for i in items])
    space = land & ~wall
    labels,n = nd.label(space)
    outside = set(labels[start])
    assert 0 not in outside
    area = np.bincount(labels.ravel())
    group = labels[sites[:,1],sites[:,0]]
    assert all(group)
    counts = Counter(group)
    heavy = Counter(g for k,g in zip(keys,group) if k in HEAVY)
    interior = sorted(set(counts)-outside)
    openings = Counter()
    candidates = []
    edges = set()
    for y,x in np.argwhere(wall):
        adj = {int(labels[j,i]) for j,i in [(y-1,x),(y+1,x),(y,x-1),(y,x+1)]
               if 0<=j<50 and 0<=i<50} - {0}
        if adj & outside:
            new = adj - outside
            openings.update(new)
            candidates.append((sum(counts[g] for g in new),int(x),int(y)))
        edges.update((a,b) for a in adj for b in adj if a<b and a in counts and b in counts)
    gain,x,y = max(candidates,default=(0,None,None))
    # Verify maximum against a direct flood fill at the reported position.
    if gain:
        modified = space.copy()
        modified[y,x] = True
        after = nd.binary_propagation(start,mask=modified)
        assert after[sites[:,1],sites[:,0]].sum()-sum(counts[g] for g in outside)==gain
    total = len(items)
    # Width diagnostic: components with at least 9 cells after a one-tile erosion.
    core,m = nd.label(nd.binary_erosion(space))
    wide = int((np.bincount(core.ravel())[1:]>=9).sum())
    return dict(rooms=len(interior),wide=wide,sites=total,
                enclosed=sum(counts[g] for g in interior),
                largest=max((counts[g] for g in interior),default=0),
                heavyInside=sum(heavy[g] for g in interior),heavyTotal=sum(heavy.values()),
                entries=sum(openings[g] for g in interior),links=len(edges),
                gain=gain,breach=f'{x}/{y}' if gain else '-',
                F=100*(1-gain/total),L=100*(wall & nd.binary_dilation(~land)).sum()/wall.sum(),
                detail=' '.join(f'{area[g]}/{counts[g]}/{heavy[g]}/{openings[g]}' for g in interior))
