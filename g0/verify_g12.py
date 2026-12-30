"""Recheck exported layouts and summary, independent of search order."""
import json
import sys
import zipfile
from collections import Counter
from itertools import combinations
import numpy as np
from check_b4 import signature, terrain
from check_b36 import catalog, Board
from export_g1 import from_board
from g12 import CORE, credit, points, spacing, Guided
from pilot_g1 import metrics


def verify(results,table,archive):
    cat = catalog(table)
    assert np.allclose(credit(np.array([9.,10.,10.01,11.,12.,13.,20.])),
                       [-.5-1/3,-.5,1,1,.5,0,0])
    totals = Counter()
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for r in map(json.loads,open(results)):
            c,f = r['card'],r['final']
            d = c['district']
            def files(stage):
                return from_board(json.loads(z.read(f"{d}/{stage}_{r['name']}.json"))['board'])
            assert signature(dict(items=files('original')))==signature(c)
            items = files('G12')
            assert signature(dict(items=items))==signature(f)
            free = terrain(d)[0]=='grass'
            for k,x,y,*_ in items:
                s=cat[0][k]
                assert 0<=x<=50-s and 0<=y<=50-s and free[y:y+s,x:x+s].all()
                free[y:y+s,x:x+s]=False
            assert Counter((k,l,m) for k,x,y,l,m in items)==Counter((k,l,m) for k,x,y,l,m in c['items'])
            assert {tuple(i) for i in items if i[0]=='Wall'}=={tuple(i) for i in c['items'] if i[0]=='Wall'}
            b=Board(c,cat)
            policy=Guided('flex',c,cat)
            policy.setup(b)
            p=points([i for i in c['items'] if i[0] in CORE],cat)
            assert np.isclose(policy.reference,spacing(p))
            assert (metrics(f,cat,Board(f,cat))<=metrics(c,cat,b)).all()
            for label in ('card','flex','final'):
                pos=points([i for i in r[label]['items'] if i[0] in CORE],cat)
                ds=np.array([np.linalg.norm(x-y) for x,y in combinations(pos,2)])
                totals[label]+=1
                totals[label+' short']+=int(sum(ds<10))
                totals[label+' preferred']+=int(sum((ds>10)&(ds<=11)))
    assert totals['final']==101
    print(totals)


if __name__=='__main__':
    verify(*sys.argv[1:])
