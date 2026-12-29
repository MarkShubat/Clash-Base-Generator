"""Offline R27.6 audit. Inputs are two saved checkpoints from the same trial."""
import collections
import json
import statistics
import sys
import numpy as np


def panels(state):
    at = state['control27']['at']
    rows = {}
    for district, r in state['districts'].items():
        for x in r['panel'] + r['panel21']:
            if x['at'] != at:
                continue
            board = x['board']
            source = ('validation' if board in r['validation']
                      else r['catalog'][board]['source'])
            for mode, y in x['results'].items():
                key = district, board, mode, json.dumps(y['waveSeeds'])
                if key in rows or y['n'] != 1:
                    raise ValueError('Duplicate or aggregated control')
                rows[key] = source, y['pct'], y['clears'], int(y['stars'] >= 2)
    selected = [v for v in rows.values() if v[0] not in ('default','validation')]
    c = state['control27']
    if (len(rows) != 192 or len(selected) != c['n'] or
            [sum(x[i] for x in selected) for i in (2,1)] != c['rank'] or
            sum(x[3] for x in selected) != c['twoPlus']):
        raise ValueError('Incomplete panel or changed scoring')
    return rows


def behavior(state):
    data = collections.defaultdict(list)
    demos = set()
    for district, r in state['districts'].items():
        for item in r['diagnostics']:
            demo = item.get('imitation27')
            if demo:
                demos.add(demo['name'])
                for name in ('weight','loss','grad'):
                    data['demo/'+name].append(demo[name])
            data['train/grad'].append(item['grad'])
        for p in r['pairs']:
            for i, wave in enumerate(p['waves'], 1):
                t = wave.get('timing', {})
                prefix = str(i)+'/'
                for name in ('troops','spellCapacity'):
                    ticks = t.get(name,{}).get('quartileTicks',[])
                    for q, tick in zip((25,50,75,100), ticks):
                        if tick is not None and tick >= 0:
                            data[prefix+name+str(q)].append(tick*.016)
                for card, tick, reserve in t.get('coreReserve',[]):
                    tag = prefix+card+'/'
                    data[tag+'reserve'].append(reserve)
                    data[tag+'noReserve'].append(int(reserve == 0))
                    last = t['troops']['quartileTicks'][-1]
                    if last is not None and last >= tick:
                        data[tag+'untilFullDeployment'].append((last-tick)*.016)
    return dict(demos=sorted(demos), recent={
        key:dict(n=len(v),mean=round(statistics.mean(v),4),median=round(statistics.median(v),4))
        for key,v in sorted(data.items())})


def report(start, current):
    if start['trial27'] != current['trial27'] or start['cards'] != current['cards']:
        raise ValueError('Different trial or card order')
    if start['trial27']['start'] != start['control27']['at'] or start['step']*16 != start['control27']['at']:
        raise ValueError('Expected initial R27.6 checkpoint')
    base, now = panels(start), panels(current)
    if base.keys() != now.keys() or any(base[k][0] != now[k][0] for k in now):
        raise ValueError('Changed panel, sources or seeds')
    groups = {}
    for source in sorted({x[0] for x in now.values()}):
        keys = [k for k in now if now[k][0] == source]
        groups[source] = dict(n=len(keys), pct=statistics.mean(now[k][1] for k in keys),
            delta=statistics.mean(now[k][1]-base[k][1] for k in keys),
            clears=sum(now[k][2] for k in keys), twoPlus=sum(now[k][3] for k in keys),
            gained=sum(now[k][2]>base[k][2] for k in keys),
            lost=sum(now[k][2]<base[k][2] for k in keys))
    norms = collections.defaultdict(lambda:[0.,0.])
    if start['model'].keys() != current['model'].keys():
        raise ValueError('Changed model')
    for k,v in start['model'].items():
        a,b = np.asarray(v,dtype=float),np.asarray(current['model'][k],dtype=float)
        if a.shape != b.shape:
            raise ValueError(k)
        group = norms[k.split('.')[0]]
        group[0] += float(np.sum(a*a))
        group[1] += float(np.sum((a-b)**2))
    changes = {k:dict(l2=y**.5,relative=(y/x)**.5 if x else None) for k,(x,y) in norms.items()}
    return dict(checkpoint=current['step']*16, control=current['control27']['at'],
                groups=groups, changes=changes, behavior=behavior(current))


if __name__ == '__main__':
    from state27 import read
    print(json.dumps(report(read(sys.argv[1]),read(sys.argv[2])),indent=2,allow_nan=False))
