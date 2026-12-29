"""python report_a4.py a4.jsonl"""
import json
import sys
import numpy as np

rows = [json.loads(s) for s in open(sys.argv[1])]
assert len(rows)==len({x['board'] for x in rows})==66
tour = [x for x in rows if '_tournament_' in x['file']]
web = [x for x in rows if '_internet_' in x['file']]
for group in (tour,web,rows):
    print('air',sum(x['air_count'] for x in group),sum(x['mines'] for x in group),
          sum(x['air_count']>0 for x in group))
for mode in ('positions','modes','both','shuffle'):
    for key in ('T','depth','proximity','ground','air','log'):
        def value(x):
            return x['base'][key]
        def delta(x):
            return x[mode][key]['delta']
        def pct(x):
            return x[mode][key]['pct']
        def frame(x):
            return value(x)-delta(x)
        def valid(group):
            return [x for x in group if key in x['base']]
        def compare(f):
            d = np.round([f(x)-f(y) for x in valid(tour) for y in valid(web)
                          if x['district']==y['district']],8)
            return (int(sum(d>0)),int(sum(d==0)),len(d))
        def summarize(group):
            g = valid(group)
            return (round(float(np.mean(list(map(delta,g)))),2),
                    round(float(np.median(list(map(pct,g)))),1),
                    sum(pct(x)>50 for x in g),sum(x[mode][key]['ties']<x['n'] for x in g))
        print(mode,key,compare(value),compare(frame),compare(delta),compare(pct),
              summarize(tour),summarize(web),summarize(rows))
        if mode=='positions':
            print('district',key,[(s,round(float(np.mean([delta(x)-delta(y) for x in valid(tour)
                  for y in valid(web) if x['district']==y['district']==s])),2))
                  for s in sorted({x['district'] for x in valid(rows)})])
for x in tour+web:
    print(x['file'],[(k,round(v['delta'],1),round(v['pct'],1)) for k,v in x['positions'].items()])
