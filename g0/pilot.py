"""G0-A pilot. Run from the extracted R27.6 root with trainer and trainer/tools on PYTHONPATH."""
import argparse
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_propagation
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial.distance import cdist

from rl import terrain as t


@lru_cache(None)
def mapdata(slug):
    path = Path('trainer/district_topologies') / f'{slug}_topology.json'
    grid = np.array(json.loads(path.read_bytes())['map']['cells'])
    start = grid == 'deployment_zone'
    walk = np.isin(grid, ['grass', 'deployment_zone', 'bridge', 'rail'])
    y, x = np.where(walk)
    src, dst, cost = [], [], []
    for dx, dy in [(1, 0), (0, 1), (1, 1), (-1, 1)]:
        u, w = x + dx, y + dy
        ok = (u >= 0) & (u < 50) & (w < 50) & walk[w % 50, u % 50]
        src.extend((50*y + x)[ok])
        dst.extend((50*w + u)[ok])
        cost.extend([np.hypot(dx, dy)] * sum(ok))
    return start, walk, csr_matrix((cost, (src, dst)), shape=(2500, 2500))


def vector(board, slug):
    """Return D,C,W,T,Z and the original area-based Z for a valid full layout."""
    start, walk, graph = mapdata(slug)
    buildings, defenses, walls, traps, masks = [], [], [], [], []
    wall = np.zeros_like(start)
    excluded = {'District Hall', 'Goblin Hall', 'Small Hut', 'Thatched Hut',
                'Army Camp', 'Spell Storage'}
    for item in t.items(board):
        key = item['key']
        x, y = t.pos(item)
        w, h = t.size(item)
        center = (x + w/2, y + h/2)
        if key == 'Wall':
            walls.append(center)
            wall[y, x] = True
        elif t.CAT[key]['kind'] == 'trap':
            traps.append(center)
        else:
            if key not in excluded and not key.endswith(('Barracks','Factory','House','Cabin')):
                defenses.append(center)
            buildings.append(center)
            mask = np.zeros_like(start)
            if key != 'Mega Tesla':
                mask[max(y-4, 0):y+h+4, max(x-4, 0):x+w+4] = True
            masks.append(mask)

    def zone(counts):
        return binary_propagation(start, structure=np.ones((3, 3)),
                                  mask=walk & ~wall & (counts == 0))

    closed = np.sum(masks, axis=0)
    initial = zone(closed)
    dist = dijkstra(graph, directed=False, indices=np.flatnonzero(initial),
                    min_only=True).reshape(50, 50)
    d = np.array(defenses)
    z = np.argwhere(initial)[:, ::-1] + .5
    air = cdist(d, z).min(1)
    ground = dist[d[:, 1].astype(int), d[:, 0].astype(int)]
    depth = np.mean((np.minimum(ground, 50) + air)/2)/35
    support = np.mean(np.minimum((cdist(d, d) <= 7).sum(1)-1, 8))/8
    wall_score = np.exp(-cdist(d, walls).min(1)/5).mean()
    trap_score = (np.exp(-cdist(traps, d).min(1)/4).mean()
                  + np.minimum(cdist(traps, z).min(1)/35, 1).mean())/2
    max_gain, penalty = 0, 0
    for center, mask in zip(buildings, masks):
        opened = zone(closed-mask)
        gain = opened.sum() - initial.sum()
        max_gain = max(max_gain, gain)
        if gain and cdist([center], z).min() <= 8:
            # Keep the original defense list, including the removed site, as in the pilot.
            after = cdist(d, np.argwhere(opened)[:, ::-1] + .5).min(1)
            penalty = max(penalty, np.mean(np.clip((air-after)/8, 0, 1)))
    return 100*np.array([min(depth, 1), support, wall_score, trap_score,
                         1-penalty, 50/(50+max_gain)])


def measure(path):
    board = json.loads(path.read_bytes())
    slug = next(s for s, bid in t.IDS.items() if bid == board['board']['id'])
    if not t.valid(slug, board):
        raise ValueError(f'Invalid layout: {path}')
    v = vector(board, slug)
    return dict(file=path.name, district=slug, board=t.ident(board),
                score=v[:5].mean(), area_score=v[[0,1,2,3,5]].mean(),
                **dict(zip(('D','C','W','T','Z','Z_area'), v.tolist())))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('layouts', nargs='+', type=Path)
    for path in parser.parse_args().layouts:
        print(json.dumps(measure(path), allow_nan=False))
