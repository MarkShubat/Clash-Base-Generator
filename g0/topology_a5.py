"""Landscape and wall interaction for fixed foundations. No quality weights."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_dilation
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from pilot import t, mapdata


def distance(mask, start, diagonal):
    edges = []
    grid = np.arange(mask.size).reshape(mask.shape)
    for dx,dy in [(1,0),(0,1)]+([(1,1),(-1,1)] if diagonal else []):
        y,x = np.where(mask)
        u,v = x+dx,y+dy
        ok = (u>=0)&(u<50)&(v<50)&mask[v%50,u%50]
        if dx and dy:
            ok &= mask[y,u%50]&mask[v%50,x]
        edges.extend((i,j,np.hypot(dx,dy)) for i,j in zip(grid[y[ok],x[ok]],grid[v[ok],u[ok]]))
    i,j,w = zip(*edges)
    graph = csr_matrix((w,(i,j)),shape=(mask.size,mask.size))
    return dijkstra(graph,directed=False,indices=np.flatnonzero(start),min_only=True).reshape(mask.shape)


def profile(board,slug):
    start,land,_ = mapdata(slug)
    wall = np.zeros_like(land)
    sites = []
    for i in t.items(board):
        if i['key']=='Wall':
            x,y = t.pos(i)
            wall[y,x] = True
        elif t.CAT[i['key']]['kind']!='trap':
            sites.append(tuple(zip(*[(y,x) for x,y in t.cells(i)])))
    assert not (start & wall).any()
    out = dict(contact=100*(wall & binary_dilation(~land)).sum()/wall.sum())
    flat = np.ones_like(land)
    for diagonal in (False,True):
        def lengths(mask):
            d = distance(mask,start,diagonal)
            return np.array([d[s].min() for s in sites])
        a,b,c,d = map(lengths,(flat,land,~wall,land & ~wall))
        common = np.isfinite(d)
        assert np.all(a<=b+1e-8) and np.all(c<=d+1e-8)
        synergy = (d[common]-b[common])-(c[common]-a[common])
        out['eight' if diagonal else 'four'] = dict(
            terrain=float(np.mean((b-a)[np.isfinite(b)])),
            wallOnly=100*np.mean(~np.isfinite(c)),
            terrainOnly=100*np.mean(~np.isfinite(b)),
            closed=100*np.mean(~common),
            joint=100*np.mean(~common & np.isfinite(b) & np.isfinite(c)),
            interaction=float(synergy.mean()) if synergy.size else None,
            q90=float(np.percentile(synergy,90)) if synergy.size else None)
    return out


if __name__=='__main__':
    for path in map(Path,sys.argv[1:]):
        b = json.loads(path.read_bytes())
        slug = next(s for s,bid in t.IDS.items() if bid==b['board']['id'])
        assert t.valid(slug,b)
        print(json.dumps(dict(file=path.stem,district=slug,**profile(b,slug)),allow_nan=False))
