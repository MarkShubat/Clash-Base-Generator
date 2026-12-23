import json,random,hashlib
from functools import lru_cache
from pathlib import Path
from collections import Counter
import layout as L
ROOT=Path(__file__).resolve().parents[1]
IDS={v[0]:k for k,v in L.DISTRICTS.items() if v[0]!='capital_peak'}
CAT=L.definitions()
INV=L.read_json(ROOT/'data/processed/inventory.json')['districts']
def items(b):return L.board_of(b)[1]
def pos(a):return a['x'],a['y']
def walls(b):return {pos(a) for a in items(b) if a['key']=='Wall'}
def ident(b):
    return hashlib.sha256(json.dumps(sorted(json.dumps(i,sort_keys=True) for i in items(L.engine_board(b)))).encode()).hexdigest()
def doc(slug,rows):return dict(kind='capital',board=dict(id=IDS[slug],items=rows))
@lru_cache(None)
def ground(slug):
    grid=L.read_json(ROOT/f'district_topologies/{slug}_topology.json')['map']['cells']
    return {(x,y) for y,row in enumerate(grid) for x,c in enumerate(row) if c=='grass'}
def size(a):
    d=CAT[a['key']]
    return d['width'],d['height']
def cells(a):
    w,h=size(a)
    return {(a['x']+i,a['y']+j) for i in range(w) for j in range(h)}
def valid(slug,b):
    return L.board_of(b)[0]==IDS[slug] and not L.validate(b) and not any(L.count_report(b))
def pack(slug,rows,r):
    for trial in range(30):
        free=ground(slug).copy()
        for a in sorted(rows,key=lambda a:(-size(a)[0]*size(a)[1],r.random())):
            choices=sorted(free)
            if not choices:break
            offset=r.randrange(len(choices))
            for x,y in choices[offset:]+choices[:offset]:
                a.update(x=x,y=y)
                tile=cells(a)
                if tile<=free:
                    free-=tile
                    break
            else:break
        else:return doc(slug,rows)
    raise RuntimeError('packing '+slug)
def base(slug):
    if slug=='golem_quarry':return L.read_json(ROOT/'scenarios/golem_quarry/baseline/base.json')
    cap=L.DISTRICTS[IDS[slug]][1]
    rows=[dict(key=k,level=min(cap,CAT[k]['maxLevel'])) for k,counts in INV[slug].items() for _ in range(counts[cap-1])]
    return pack(slug,rows,random.Random(900))
def library(slug,root):
    folder=root/slug
    sets=[{},{}]
    for dst,path in zip(sets,[folder,folder/'validation']):
        path.mkdir(exist_ok=True,parents=True)
        for f in sorted(path.glob('*.json')):
            try:
                b=L.read_json(f)
                if not valid(slug,b):raise ValueError('geometry or inventory')
                dst[ident(b)]=L.engine_board(b)
            except Exception as e:print('R9 · пропуск',f.name,str(e)[:120],flush=True)
    train,hold=sets
    for k in hold:train.pop(k,None)
    return train,hold
OPS=('single','segment','reshape','cluster','building','mixed','walls','rebuild','cross','mode')
def change(slug,parent,op,seed,donor=None):
    r=random.Random(seed)
    rows=[dict(a) for a in items(parent)]
    ws=[a for a in rows if a['key']=='Wall']
    bs=[a for a in rows if a['key']!='Wall']
    free=ground(slug)-set.union(*(cells(a) for a in rows))
    def move(group):
        nonlocal free
        old=set.union(*(cells(a) for a in group))
        ok=free|old
        x,y=pos(group[0])
        for u,v in r.sample(sorted(ok),len(ok)):
            if (u,v)==(x,y):continue
            if all((i+u-x,j+v-y) in ok for i,j in old):
                free=ok-{(i+u-x,j+v-y) for i,j in old}
                for a in group:a.update(x=a['x']+u-x,y=a['y']+v-y)
                return True
        return False
    if op=='rebuild':return pack(slug,rows,r)
    if op=='mode':
        a=r.choice([a for a in bs if a['key'] in L.MODES])
        a['mode']=r.choice([m for m in L.MODES[a['key']] if m!=a.get('mode')])
    elif op=='cluster':
        for a in r.sample(bs,len(bs)):
            nearby=sorted(ws,key=lambda w:min(abs(w['x']-x)+abs(w['y']-y) for x,y in cells(a)))
            if move([a]+nearby[:r.randint(1,5)]):break
    elif op=='segment':
        lookup={pos(a):a for a in ws}
        for a in r.sample(ws,len(ws)):
            group=[a]
            for _ in range(r.randint(1,10)):
                n=[lookup[p] for x,y in map(pos,group) for p in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)) if p in lookup and lookup[p] not in group]
                if not n:break
                group.append(r.choice(n))
            if len(group)>1 and move(group):break
    elif op=='reshape':
        for a in r.sample(ws,r.randint(2,10)):
            x,y=pos(r.choice(ws))
            spots=sorted(free & {(x+1,y),(x-1,y),(x,y+1),(x,y-1)})
            if spots:
                p=r.choice(spots);free.remove(p);free.add(pos(a));a.update(x=p[0],y=p[1])
    elif op=='cross':
        other=items(donor)
        u,v=pos(r.choice(other))
        used=set()
        for src in sorted(other,key=lambda a:(a['x']-u)**2+(a['y']-v)**2)[:40]:
            pool=[a for a in rows if a['key']==src['key'] and id(a) not in used]
            if not pool:continue
            a=r.choice(pool)
            if cells(src)<=free|cells(a):
                free=(free|cells(a))-cells(src)
                a.update(x=src['x'],y=src['y']);used.add(id(a))
    else:
        group={'single':[r.choice(ws)],'walls':ws,'building':r.sample(bs,r.randint(1,5)),
               'mixed':r.sample(bs,5)+r.sample(ws,12)}[op]
        for a in group:move([a])
    return doc(slug,rows)
