"""python report_a2.py rows [pilot_archive_dir]"""
import json,sys
from pathlib import Path

import numpy as np

rows = [json.loads(x) for x in open(sys.argv[1])]
districts = sorted(set(x['district'] for x in rows))
assert len(set(x['board'] for x in rows)) == len(rows) == 66
for x in rows:
    x['family'] = x['file'][len(x['district'])+1:].split('.')[0].split('_')[0]
if len(sys.argv)>2:
    root = Path(sys.argv[2])
    cutoff = 2000000 + json.loads((root/'metrics.json').read_bytes())['episodes']
    for s in districts:
        games = [g for g in json.loads((root/(s+'.json')).read_bytes())
                 if g['version']==27 and g['source']=='human' and not g['finishOnly']
                 and g['sampleSeed']<cutoff]
        for x in rows:
            if x['district']==s:
                values = [g['score'][1] for g in games if g['board']==x['board']]
                if values:
                    x['damage'] = np.mean(values)
source = [(x,y) for x in rows for y in rows if x['district']==y['district']
          and x['family']=='tournament' and y['family']=='internet']
assert len(source)==48
damage = [(x,y) for x in rows for y in rows if x['district']==y['district']
          and 'damage' in x and 'damage' in y and x['damage']<y['damage']]
sub = [(x,y) for x,y in damage if {x['family'],y['family']}=={'internet','tournament'}]
same = [(x,y) for x,y in damage if x['family']==y['family'] in ('internet','tournament')]
for r in ('4','7','10','14'):
    for x in rows:
        f = x['radii'][r]['features']
        x['scores'] = dict(f,extra=(5*x['score']+f['variety'])/6,A0=x['score'],plus=(5*x['score']+f['graph'])/6)
    for k in ('extra','A0','density','weak','variety','mutual','mix','graph','plus'):
        def compare(group):
            d = [round(x['scores'][k]-y['scores'][k],9) for x,y in group
                 if k in x['scores'] and k in y['scores']]
            return (sum(i>0 for i in d),d.count(0),len(d))
        print(r,k,*(compare(g) for g in (source,damage,sub,same)))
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
    nondef = [(x,y) for x,y in damage if 'default' not in (x['family'],y['family'])]
    for k in ('extra','A0','graph','plus','variety'):
        print('nondefault',r,k,compare(nondef),[compare([(x,y) for x,y in nondef if x['district']==s])[0] for s in districts])
    if r=='10':
        for s in districts:
            group = [x for x in rows if x['district']==s and x['family'] in ('internet','tournament')]
            print('rank',s,[(x['file'][len(s)+1:-5],round(x['score'],1),round(x['scores']['graph'],1),round(float(x.get("damage",np.nan)),1)) for x in sorted(group,key=lambda x:-x['score'])])
    for key in ('Cannon|Cannon','Air Bombs|Spear Thrower'):
        print(key,r,[sum(int(np.sign(x['radii'][r]['pairs'][key]-y['radii'][r]['pairs'][key])) for x,y in source if x['district']==s) for s in districts])
    def relative(x):
        rates = x['radii'][r]['pairs']
        return rates['Cannon|Cannon']-np.mean([rates['Cannon|'+k] for k in ('Spear Thrower','District Hall')]+[rates['Air Defense|Cannon'],rates['Air Bombs|Cannon']])
    for group in (source,nondef,sub,same):
        dif = np.round([relative(y)-relative(x) for x,y in group],9)
        print('spread',r,int(sum(dif>0)),int(sum(dif==0)),len(dif))
