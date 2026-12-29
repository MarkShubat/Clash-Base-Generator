"""Static coverage on cell centres, from E5_catalog.zip and R27.6."""
from pathlib import Path
from functools import lru_cache
from collections import defaultdict
import csv, io, json, lzma, zipfile
import numpy as np
from scipy import ndimage as nd
from rl import terrain as t


def table(name):
    with zipfile.ZipFile('E5_catalog.zip') as z:
        data = z.read('assets/logic/capital_' + name + '.csv')
    if data.startswith(b'Sig:'):
        data = data[68:]
        data = lzma.decompress(data[:9] + bytes(4) + data[9:], format=lzma.FORMAT_ALONE)
    rows = csv.reader(io.StringIO(data.decode('utf-8-sig')))
    keys = next(rows)
    next(rows)
    result = {}
    for row in rows:
        if row[0]:
            levels = result[row[0]] = []
        levels.append(dict(zip(keys, row)))
    return result



Y, X = np.indices((50, 50)) + .5
HEAVY = {'Rocket Artillery', 'Blast Bow'}
AREA = {'Bomb Tower', 'Multi Mortar', 'Crusher', 'Air Bombs'}
SPECIAL = {'Reflector', 'Goblin Thrower', 'Mega Tesla'}


@lru_cache(None)
def stats(kind, key, level):
    rows = table(kind)[key]
    if not 1 <= level <= len(rows):
        raise ValueError((key, level))
    return {j: v for row in rows[:level] for j, v in row.items() if v}


def reach(x, y, r):
    d = np.hypot(X-x, Y-y)
    return (d >= float(r.get('MinAttackRange', 0))/100) & (d <= float(r['AttackRange'])/100)


def maps(board, slug):
    grid = np.array(json.loads(Path(f'trainer/district_topologies/{slug}_topology.json').read_bytes())['map']['cells'])
    layers = defaultdict(lambda: np.zeros(X.shape))
    built, walls = np.zeros_like(X, bool), np.zeros_like(X, bool)
    sources = []
    defense = np.zeros_like(built)
    for i in t.items(board):
        k = i['key']
        if t.CAT[k]['kind'] == 'trap':
            continue
        x, y = t.pos(i)
        w, h = t.size(i)
        if k == 'Wall':
            walls[y, x] = True
            continue
        built[y:y+h, x:x+w] = True
        r = stats('buildings', k, i['level'])
        cx, cy = x+w/2, y+h/2
        if 'DefenceTroopCharacter' in r:
            troop = stats('characters', r['DefenceTroopCharacter'], int(r['DefenceTroopLevel']))
            layers[k + '_at_post'] += reach(cx, cy, troop)
            continue
        if 'AttackRange' not in r:
            continue
        defense[y:y+h, x:x+w] = True
        mask = reach(cx, cy, r)
        sources.append((k, cx, cy, mask))
        layers[k] += mask
        for mode in ('Ground', 'Air'):
            if r.get(mode+'Targets') != 'TRUE':
                continue
            m = mode.lower()+'_'
            if k in SPECIAL:
                layers[m+'conditional'] += mask
                continue
            group = ('heavy' if k in HEAVY else 'area' if k in AREA else
                     'chain' if 'ChainAttackDepth' in r else
                     'pierce' if r.get('PenetratingProjectile') == 'TRUE' else 'direct')
            layers[m+group] += mask
            cycle = float(r['AttackSpeed'])/1000
            count = int(r.get('BurstCount', 1))
            gap = float(r.get('BurstDelay', 0))/1000
            hit = float(r.get('Damage', 0)) or float(r['DPS'])*cycle/count
            period = max(cycle, count*gap)
            layers[m+'nominal'] += mask * (float(r.get('DPS', 0)) or hit*count/period)
            layers[m+'first'] += mask*hit
            for seconds in (3, 5, 10):
                shots = sum(max(0, int(np.ceil((seconds-n*gap)/period-1e-9))) for n in range(count))
                layers[m+str(seconds)] += mask*shots*hit
    walk = np.isin(grid, ['grass','deployment_zone','bridge','rail'])
    layers.update(defense=defense, built=built, walls=walls, walk=walk, start=grid=='deployment_zone')
    for mode in ('ground_', 'air_'):
        layers[mode+'splash'] = layers[mode+'heavy'] + layers[mode+'area']
    return layers, sources


def measure(layers, sources):
    out = {}
    free = layers['walk'] & ~layers['walls'] & ~layers['built']
    for radius in (1, 2, 3, 4, 5, 6):
        close = free & (nd.distance_transform_edt(~layers['defense']) <= radius)
        field = layers['ground_splash']
        out[f'def_{radius}_n'] = int(close.sum())
        out[f'def_{radius}_zero'] = int((close & (field == 0)).sum())
        out[f'def_{radius}_thin'] = int((close & (field <= 1)).sum())
        if radius == 2:
            out['def_loss'] = max(((int((close & mask & (field == 1)).sum()), k, cx, cy)
                                  for k,cx,cy,mask in sources if k in HEAVY), default=None)
    for mode in ('ground','air'):
        area = np.ones_like(free) if mode == 'air' else free
        near = nd.distance_transform_edt(~layers['built'])
        for radius in (1, 2, 3):
            region = area & (near <= radius)
            for kind in ('heavy','splash'):
                field = layers[mode+'_'+kind]
                weak = region & (field == 0)
                p = f'{mode}_{kind}_{radius}'
                out[p+'_n'] = int(region.sum())
                out[p+'_zero'] = int(weak.sum())
                out[p] = round(100*weak.sum()/region.sum(), 3)
                if radius != 2:
                    continue
                labels, n = nd.label(weak)
                sizes = np.bincount(labels.ravel(), minlength=2)[1:]
                out[p+'_largest'] = int(sizes.max())
                if n:
                    y,x = np.where(labels == 1+sizes.argmax())
                    out[p+'_box'] = list(map(int,[x.min(),y.min(),x.max(),y.max()]))
                out[p+'_one'] = round(100*np.mean(field[region] == 1), 3)
                out[p+'_loss'] = max(((int((mask & region & (field==1)).sum()), k, cx, cy)
                                     for k,cx,cy,mask in sources if k in HEAVY), default=None)
    return out


if __name__ == '__main__':
    import sys
    for path in map(Path, sys.argv[1:]):
        b = json.loads(path.read_bytes())
        slug = {v:k for k,v in t.IDS.items()}[b['board']['id']]
        if not t.valid(slug,b):
            raise ValueError(path)
        layers, sources = maps(b, slug)
        row = dict(name=path.stem, slug=slug, ident=t.ident(b)[:12], **measure(layers, sources))
        np.savez_compressed(row['ident']+'.npz', **layers)
        print(json.dumps(row))
