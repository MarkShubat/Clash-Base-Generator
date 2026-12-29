"""python report_a3.py a3.jsonl"""
import json
import sys
import numpy as np

rows = [json.loads(line) for line in open(sys.argv[1])]
assert len(rows)==len({r['board'] for r in rows})==66
districts = sorted({r['district'] for r in rows})
tour = [r for r in rows if '_tournament_' in r['file']]
web = [r for r in rows if '_internet_' in r['file']]
pairs = [(x,y) for x in tour for y in web if x['district']==y['district']]
assert len(pairs)==48


def compare(fn):
    d = np.round([fn(x)-fn(y) for x,y in pairs],8)
    return (int(sum(d>0)),int(sum(d==0)),round(float(np.mean(d)),2))


for mode in ('all','guns'):
    for key in rows[0]['base']:
        if not all(key in r['base'] for r in rows):
            continue
        def delta(r):
            return r[mode][key]['delta']
        def pct(r):
            return r[mode][key]['pct']
        def raw(r):
            return r['base'][key]
        def frame(r):
            return raw(r)-delta(r)
        print(mode,key,compare(raw),compare(frame),compare(delta),compare(pct),
              *[(round(float(np.median(list(map(pct,group)))),1),sum(pct(r)>50 for r in group))
                for group in (tour,web,rows)])
        if key in ('A0','variety14','spread10'):
            print('by-district',mode,key,[(s,round(float(np.mean([delta(x)-delta(y)
                  for x,y in pairs if x['district']==s])),2)) for s in districts])
for r in tour+web:
    print('layout',r['file'],*[round(r[m][k]['pct'],1) for m,k in
        [('all','A0'),('all','D'),('guns','variety14'),('guns','spread10')]])
