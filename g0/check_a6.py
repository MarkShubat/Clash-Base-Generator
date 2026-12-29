"""python check_a6.py scores.csv"""
import csv
import sys
from collections import Counter
from statistics import mean

rows = list(csv.DictReader(open(sys.argv[1])))
assert len(rows)==len({r['id'] for r in rows})==110
districts = sorted({r['district'] for r in rows})
pairs = [(x,y) for x in rows for y in rows if x['district']==y['district']
         and x['kind']=='tournament' and y['kind']=='internet']
models = ['Area','A0','A2','Core','Full']


def new(x):
    return x['status']=='new'


def wins(group,k):
    return sum(float(x[k])>float(y[k]) for x,y in group)


def show(title,group):
    print(title,len(group),[wins(group,k) for k in models],
          [sum(float(x[k])==float(y[k]) for x,y in group) for k in models])


if __name__=='__main__':
    print(Counter(x['kind'] for x in rows))
    show('all',pairs)
    show('either',[(x,y) for x,y in pairs if new(x) or new(y)])
    for a in [False,True]:
        for b in [False,True]:
            show(f'new T={a} I={b}',[(x,y) for x,y in pairs if new(x)==a and new(y)==b])
    groups = [[(x,y) for x,y in pairs if x['district']==s] for s in districts]
    for s,g in zip(districts,groups):
        show(s,g)
    for k in models:
        loo = [100*wins([p for p in pairs if p[0]['district']!=s],k)/
               sum(x['district']!=s for x,y in pairs) for s in districts]
        print(k,'macro',100*mean(wins(g,k)/len(g) for g in groups),'omitting one district',min(loo),max(loo))
    for source in ['default','itzu','yp','gep']:
        show('tournament vs '+source,[(x,y) for x in rows for y in rows if x['district']==y['district']
             and x['kind']=='tournament' and y['kind']==source])
    show('any vs default',[(x,y) for x in rows for y in rows if x['district']==y['district']
         and x['kind']!='default' and y['kind']=='default'])
    for k in ['P','G','L','F','rooms','wide','enclosed','largest','entries','links','dV','dT']:
        print(k,wins(pairs,k),sum(float(x[k])==float(y[k]) for x,y in pairs))
    for k in ['P','G','L','F']:
        for x in rows:
            x['minus'+k]=(10*float(x['Full'])-float(x[k]))/9
        for m in [k,'minus'+k]:
            print(m,*[wins(g,m) for g in [pairs,[(x,y) for x,y in pairs if new(x) or new(y)],
                                          [(x,y) for x,y in pairs if new(x) and new(y)]]])
    print('flips',Counter((float(x['A0'])>float(y['A0']),float(x['Full'])>float(y['Full'])) for x,y in pairs))
    show('validation vs internet',[(x,y) for x,y in pairs if x['split']=='validation'])
    external = [(x,y) for x in rows for y in rows if x['district']==y['district']
                and x['kind'] in ('gep','yp','itzu') and y['kind']=='internet']
    show('gep/yp/itzu vs internet',external)
    print('no F on external',wins(external,'minusF'))
    def style(x):
        ratio = int(x['enclosed'])/int(x['sites'])
        return int(ratio>=.25)+int(ratio>=.75)
    for family in ('internet','tournament'):
        print(family,Counter(style(x) for x in rows if x['kind']==family))
    for i in range(3):
        g = [(x,y) for x,y in pairs if style(x)==style(y)==i]
        show('same style '+str(i),g)
    g = [(x,y) for x,y in pairs if style(x)==style(y)]
    show('same style',g)
    print('same style noF',wins(g,'minusF'))
