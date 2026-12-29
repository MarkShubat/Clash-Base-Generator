"""Four-way paths. Allow at most one wall tile per path, independently per site."""
import json
from pathlib import Path
import sys
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from pilot import t, mapdata, binary_propagation


def paths(land,wall,start):
    y,x = np.where(land)
    edges = []
    for dx,dy in [(0,1),(0,-1),(1,0),(-1,0)]:
        u,v = x+dx,y+dy
        ok = (u>=0)&(u<50)&(v>=0)&(v<50)&land[v%50,u%50]
        a,b = (50*y+x)[ok],(50*v+u)[ok]
        hit = wall.ravel()[b]
        edges.extend([(a,b+2500*hit),(a[~hit]+2500,b[~hit]+2500)])
    i,j = (np.concatenate(seq) for seq in zip(*edges))
    graph = csr_matrix((np.ones(len(i)),(i,j)),shape=(5000,5000))
    d = dijkstra(graph,indices=np.flatnonzero(start),min_only=True).reshape(2,2500)
    return d[0],d.min(0)


def test(board,slug):
    start,land,_ = mapdata(slug)
    wall = np.zeros_like(land)
    sites = []
    exclusion = wall.copy()
    for i in t.items(board):
        if i['key']=='Wall':
            x,y = t.pos(i)
            wall[y,x] = True
        elif t.CAT[i['key']]['kind']!='trap':
            if i['key']!='Mega Tesla':
                x,y = t.pos(i)
                w,h = t.size(i)
                exclusion[max(0,y-4):y+h+4,max(0,x-4):x+w+4] = True
            sites.append([50*y+x for x,y in t.cells(i)])
    def lengths(d):
        return np.array([d[s].min() for s in sites])
    expanded = binary_propagation(start, structure=np.ones((3,3)),mask=land & ~wall & ~exclusion)
    def evaluate(start):
        base = lengths(paths(land,np.zeros_like(wall),start)[0])
        zero,one = map(lengths,paths(land,wall,start))
        assert np.all(base<=one) and np.all(one<=zero)
        out = {}
        reachable = np.isfinite(base)
        for k,v in [('zero',zero),('one',one)]:
            mask = np.isfinite(v)
            out[k] = dict(closed=100*(~mask & reachable).sum()/reachable.sum(),
                          detour=float((v[mask]-base[mask]).mean()) if mask.any() else None,
                          long=100*np.mean(v[reachable]-base[reachable]>=10))
        return out
    return dict(static=evaluate(start),expanded=evaluate(expanded))



if __name__=='__main__':
    for p in map(Path,sys.argv[1:]):
        b = json.loads(p.read_bytes())
        slug = next(s for s,bid in t.IDS.items() if bid==b['board']['id'])
        assert t.valid(slug,b)
        print(json.dumps(dict(file=p.stem,**test(b,slug)),allow_nan=False))
