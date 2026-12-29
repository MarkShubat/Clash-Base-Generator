"""Run from R27.6 root like graph_a2.py, using only full layouts."""
import argparse
import json
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from graph_a2 import graph, stats, SPECIAL
from pilot import measure, t, vector


def gun(i):
    r = stats('buildings', i['key'], i['level'])
    return ('AttackRange' in r and i['key'] not in SPECIAL
            and 'DefenceTroopCharacter' not in r)


def values(board, slug, frozen=None):
    v = frozen if frozen is not None else vector(board, slug)[:5]
    out = dict(zip('DCWTZ', v))
    out['A0'] = np.mean(v)
    g = graph(board)
    for radius, data in g.items():
        for key, value in data['features'].items():
            out[key+str(radius)] = value
        out['spread'+str(radius)] = 100*(1-data['pairs']['Cannon|Cannon'])
    return out


def run(args):
    path, n = args
    row = measure(path)
    slug = row['district']
    original = json.loads(path.read_bytes())
    base = values(original, slug)
    result = dict(file=path.stem, district=slug, board=row['board'], base=base)
    for mode in ('all','guns'):
        rng = np.random.default_rng([20261230, int(row['board'][:8],16), int(mode=='guns')])
        board = json.loads(path.read_bytes())
        groups = defaultdict(list)
        for i in t.items(board):
            if i['key']=='Wall' or t.CAT[i['key']]['kind']=='trap':
                continue
            if mode=='all' or gun(i):
                groups[t.size(i)].append(i)
        blocks = [(items, [t.pos(i) for i in items]) for items in groups.values()
                  if len({i['key'] for i in items})>1]
        samples = []
        fixed = [base[k] for k in 'DCWTZ'] if mode=='guns' else None
        for j in range(n):
            for items, positions in blocks:
                for i, idx in zip(items, rng.permutation(len(items))):
                    i['x'], i['y'] = positions[idx]
            if not t.valid(slug, board):
                raise ValueError((path, mode, j))
            if fixed and j in (0,n-1):
                np.testing.assert_allclose(vector(board,slug)[:5], fixed)
            samples.append(values(board, slug, fixed))
        result[mode] = {}
        for k, value in base.items():
            delta = np.round([value-s[k] for s in samples], 9)
            result[mode][k] = dict(delta=delta.mean(), pct=100*((delta>0).mean()+.5*(delta==0).mean()),
                                   ties=int((delta==0).sum()))
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('files', nargs='+', type=Path)
    p.add_argument('--n', type=int, default=128)
    p.add_argument('--jobs', type=int, default=6)
    a = p.parse_args()
    with Pool(a.jobs) as pool:
        for row in pool.imap(run, [(f,a.n) for f in a.files]):
            print(json.dumps(row, allow_nan=False), flush=True)
