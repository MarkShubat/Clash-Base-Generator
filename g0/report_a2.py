"""python report_a2.py rows"""
import json,sys

import numpy as np

rows = [json.loads(x) for x in open(sys.argv[1])]
districts = sorted(set(x['district'] for x in rows))
assert len(set(x['board'] for x in rows)) == len(rows) == 66
for x in rows:
    x['family'] = x['file'][len(x['district'])+1:].split('.')[0].split('_')[0]
source = [(x,y) for x in rows for y in rows if x['district']==y['district']
          and x['family']=='tournament' and y['family']=='internet']
assert len(source)==48
for r in ('4','7','10','14'):
    for x in rows:
        f = x['radii'][r]['features']
        x['scores'] = dict(f,extra=(5*x['score']+f['variety'])/6,A0=x['score'],plus=(5*x['score']+f['graph'])/6)
    for k in ('extra','A0','density','weak','variety','mutual','mix','graph','plus'):
        def compare(group):
            d = [round(x['scores'][k]-y['scores'][k],9) for x,y in group
                 if k in x['scores'] and k in y['scores']]
            return (sum(i>0 for i in d),d.count(0),len(d))
        print(r,k,compare(source))
    for s in districts:
        group = [(x,y) for x,y in source if x['district']==s]
        print(s,*(sum(x['scores'][key]>y['scores'][key] for x,y in group)
                  for key in ('A0','graph','plus')))
        for x,y in group:
            if (x['score']>y['score'])!=(x['scores']['plus']>y['scores']['plus']):
                print('flip',x['file'],y['file'],round(x['score']-y['score'],2))
    rates = [x['radii'][r]['pairs'] for x in rows]
    pairs = set().union(*rates)
    summary = []
    for key in pairs:
        diffs = [x['radii'][r]['pairs'][key]-y['radii'][r]['pairs'][key] for x,y in source
                 if key in x['radii'][r]['pairs'] and key in y['radii'][r]['pairs']]
        if len(diffs)==48:
            summary.append((sum(int(np.sign(v)) for v in diffs),key,diffs.count(0)))
    print('pairs',len(pairs),len(summary),sorted(summary)[:3],sorted(summary)[-3:])
    if r=='10':
        for s in districts:
            group = [x for x in rows if x['district']==s and x['family'] in ('internet','tournament')]
            print('rank',s,[(x['file'][len(s)+1:-5],round(x['score'],1),round(x['scores']['graph'],1)) for x in sorted(group,key=lambda x:-x['score'])])
    for key in ('Cannon|Cannon','Air Bombs|Spear Thrower'):
        print(key,r,[sum(int(np.sign(x['radii'][r]['pairs'][key]-y['radii'][r]['pairs'][key])) for x,y in source if x['district']==s) for s in districts])
    def relative(x):
        rates = x['radii'][r]['pairs']
        return rates['Cannon|Cannon']-np.mean([rates['Cannon|'+k] for k in ('Spear Thrower','District Hall')]+[rates['Air Defense|Cannon'],rates['Air Bombs|Cannon']])
    for group in (source,):
        dif = np.round([relative(y)-relative(x) for x,y in group],9)
        print('spread',r,int(sum(dif>0)),int(sum(dif==0)),len(dif))
