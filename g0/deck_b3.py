"""python deck_b3.py docs/G0-A6.csv docs/b1/oof.csv trainer/rl/hof.json > G0-110.json"""
import csv, json, random, sys
from itertools import combinations
from collections import Counter
from rl import terrain as t

rng = random.Random(310110)
meta = {r['name']:r for r in csv.DictReader(open(sys.argv[1]))}
scores = {r['name']:r for r in csv.DictReader(open(sys.argv[2]))}
pool = json.load(open(sys.argv[3]))
cards, by_id, main, more, repeats = {}, {}, [], [], []
for ix,(slug,(train,val,boards)) in enumerate(sorted(pool.items())):
    groups = {}
    for uid,rec in sorted((train|val).items()):
        name = rec['name']
        assert uid.startswith(meta[name]['id']) and t.ident(boards[uid])==uid and t.valid(slug,boards[uid])
        groups.setdefault(meta[name]['kind'],[]).append(name)
        by_id[name]=uid
        cards[uid]=dict(district=slug,items=[[i['key'],i['x'],i['y'],i['level'],i.get('mode')]
                                            for i in t.items(boards[uid])])
    for g in groups.values():
        rng.shuffle(g)
    tour=groups['tournament']
    web=groups['internet']
    extra=groups['yp']+groups['gep']+groups.get('itzu',[])
    rng.shuffle(extra)
    panel=tour+web[:6-len(tour)]+extra[:2]
    assert len(panel)==8
    # Reserve one within tournament, one within internet or between sources.
    control=[tuple(tour[:2]),(web[0],web[1] if ix%2 else tour[2])]
    taken={frozenset(p) for p in control}
    while True:
        rng.shuffle(panel)
        chain=list(zip(panel,panel[1:]))
        if not any(frozenset(p) in taken for p in chain):
            break
    taken.update(map(frozenset,chain))
    tasks=[('control',*p) for p in control]+[('link',*p) for p in chain]
    options=[p for p in combinations(panel,2) if frozenset(p) not in taken]
    def gap(p,k):
        return float(scores[p[0]][k])-float(scores[p[1]][k])
    for rule in ['close','contrast']+(['random'] if ix%2==0 else []):
        rng.shuffle(options)
        if rule=='close':
            same=[p for p in options if meta[p[0]]['kind']==meta[p[1]]['kind']]
            pair=min(same or options,key=lambda p:abs(gap(p,'ML')))
        elif rule=='contrast':
            pair=min(options,key=lambda p:gap(p,'ML')*gap(p,'Full'))
        else:
            pair=options[0]
        tasks.append((rule,*pair))
        options.remove(pair)
    main.extend(tasks)
    repeats.append(rng.choice([p for p in tasks if p[0]=='link']))
    anchors=panel.copy()
    for name in sorted(set(sum(groups.values(),[]))-set(panel)):
        if len(anchors)<2:
            anchors=panel.copy()
        more.extend([('extra',name,anchors.pop()),('extra',name,anchors.pop())])

def interleave(tasks):
    result=[]
    while tasks:
        count=Counter(meta[a]['district'] for _,a,b in tasks)
        last=meta[result[-1][1]]['district'] if result else ''
        choices=[p for p in tasks if meta[p[1]]['district']!=last] or tasks
        rng.shuffle(choices)
        p=max(choices,key=lambda x:count[meta[x[1]]['district']])
        tasks.remove(p)
        result.append(p)
    return result

# Place repeated links first in the first half, then insert reversed copies later.
rng.shuffle(repeats)
for p in repeats:
    main.remove(p)
queue=interleave(main)
for at,p in zip(sorted(rng.sample(range(40),8)),repeats):
    queue.insert(at,p)
rng.shuffle(repeats)
for at,p in zip(sorted(rng.sample(range(62,100),8)),repeats):
    queue.insert(at,('repeat',p[1],p[2]))
assert len(queue)==100 and len(more)==92
queue+=interleave(more)
tasks=[]
seen={}
for n,(rule,a,b) in enumerate(queue,1):
    assert meta[a]['district']==meta[b]['district'] and a!=b
    key=frozenset((a,b))
    prior=seen.get(key)
    if rule=='repeat':
        assert prior and n-prior>=20
        l,r=tasks[prior-1]['right'],tasks[prior-1]['left']
    else:
        assert not prior
        l,r=rng.sample([by_id[a],by_id[b]],2)
        seen[key]=n
    tasks.append(dict(id=n,left=l,right=r,group=rule,repeatOf=prior))
assert len(cards)==110 and {v for p in tasks for v in [p['left'],p['right']]}==set(cards)
print(json.dumps(dict(format='G0.deck.1',version='R27.6-B3-01',cards=cards,pairs=tasks),
                 separators=(',',':')))
