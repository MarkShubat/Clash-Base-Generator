"""python score_a6.py bases trainer/rl/hof.json graph110 near110 > scores.csv"""
import csv
import json
import sys
from pool_a6 import pool
from exact_a3 import exact
from rooms_a5 import rooms
from coverage_a1 import maps, measure
from pilot import t


def read(path):
    return {x['board']:x for x in map(json.loads,open(path))}


def score(args):
    boards = pool(*args[:2])
    graph,near = map(read,args[2:])
    assert set(graph)==set(near)=={v[2] for v in boards.values()}
    for name,(s,b,bid,split,status) in sorted(boards.items()):
        row,trap = graph[bid],near[bid]
        assert trap['near']==6 and trap['n']==128
        kind = name[len(s)+1:].split('_')[0]
        out = dict(name=name,id=bid[:12],district=s,kind=kind,split=split,status=status)
        layers,sources = maps(b,s)
        cov = measure(layers,sources)
        room = rooms(b,layers)
        P = 100-(cov['ground_splash_2']+cov['air_splash_2'])/2
        G = row['radii']['10']['features']['graph']
        V = row['radii']['14']['features']['variety']
        dV = exact(b)['variety14']
        dT = trap['positions']['T']['delta']
        A0 = row['score']
        A2 = (5*A0+V)/6
        Core = A2+(dV+dT/2)/6
        Full = (6*Core+P+G+room['L']+room['F'])/10
        yield dict(out,Area=row["area_score"],A0=A0,A2=A2,Core=Core,Full=Full,
                   **{k:row[k] for k in 'DCWTZ'},V=V,dV=dV,dT=dT,P=P,G=G,**room)


if __name__=='__main__':
    rows = list(score(sys.argv[1:]))
    w = csv.DictWriter(sys.stdout,list(rows[0]))
    w.writeheader()
    w.writerows(rows)
