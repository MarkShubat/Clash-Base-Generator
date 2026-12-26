"""R21.1 curriculum and Dragon Cliffs constraints. No deployment scripting."""
import random

DRAGON='InfernoDragon'
GOLEM='Mountain Golem'
SPARK='Mega Sparky'
HASTE='Endless Haste'
WIZ='Super Wizard'
HOG='Hog Squad'
STYLES=('dc_ground','dc_air','dc_golem','dc_sparky','dc_wizard','dc_any')
NORMAL=('golem_haste','sparky_haste','sparky','air','freeze','balloons_haste','carts','nopekka','haste')
WEIGHTS=((7,5,5,6,5,4,4,3,1),(6,4,5,5,5,3,3,3,1),(5,3,4,5,4,2,3,3,1))
CLIFFS=((10,8,5,5,4,5,3),(9,7,4,4,4,4,3),(8,6,4,3,3,3,3))

def plan(delta):
    i=0 if delta<15000 else 1 if delta<25000 else 2
    return {'*':dict(zip(NORMAL,WEIGHTS[i],strict=True)),
            'dragon_cliffs':dict(zip((*STYLES,'freeze'),CLIFFS[i],strict=True))}

def minimum(seed,style):
    # Shared minimum for both competitors. Leave support room for Golem.
    n=random.Random(seed//2).choices(range(1,7),weights=[20,25,20,15,10,10])[0]
    return min(n,5) if style=='dc_golem' else n

def needs(style,seed):
    if style=='dc_wizard':return {WIZ:6}
    req={DRAGON:minimum(seed,style)}
    if style=='dc_ground':req[HOG]=2
    if style=='dc_golem':req[GOLEM]=1
    if style=='dc_sparky':req[SPARK]=1
    return req

def mask(style,seed,names,cost,counts,legal,left,kind,phase,air):
    if kind:
        if style=='dc_wizard':legal[names.index(HASTE)]=False
        return
    if style=='dc_wizard':
        legal[names.index(GOLEM)]=False
        if counts[names.index(WIZ)]>=8:legal[names.index(WIZ)]=False
    req=needs(style,seed)
    missing={names.index(c):n-counts[names.index(c)] for c,n in req.items() if counts[names.index(c)]<n}
    reserve=sum(cost[j]*n for j,n in missing.items())
    allowed=cost<=left-reserve
    for j in missing:allowed[j]=True
    legal &= allowed
    if style=='dc_air':
        # Reserve the remaining air budget after paying for required Infernos.
        gap=max(0,150-int(cost[air]@counts[air])-reserve)
        if gap:legal &= air | (cost<=left-reserve-max(10,gap))
        for j in (legal & air).nonzero()[0]:
            if j not in missing and left-reserve-cost[j]==5 and gap>cost[j]:
                legal[j]=False

def met(style,seed,cards,air,costs):
    if style=='dc_air' and sum(costs[c] for c in cards if c in air)<150:return False
    if style=='dc_wizard' and cards.count(WIZ)>8:return False
    return all(cards.count(c)>=n for c,n in needs(style,seed).items())

def observe(b,registry):
    sides={r[0]:r[1] for r in b.snapshot['actorVisualFrame'][1]}
    return [[int(i),int(hp),int(full)] for i,k,x,y,hp,full in b.snapshot['actorFrame'][1]
            if sides.get(i)==1 and registry.get(k,'').removeprefix('capital:')=='Defensive Super Dragon']

def current(delta,path):
    if not path:return plan(delta)
    import json
    from pathlib import Path
    from rl.focus import validate
    rows=json.loads(Path(path).read_text())
    validate(rows)
    i=0 if delta<15000 else 1 if delta<25000 else 2
    return {'*':{k:r[i] for k,r in zip(NORMAL,rows[:9],strict=True)},
            'dragon_cliffs':{k:r[i] for k,r in zip((*STYLES,'freeze'),rows[9:],strict=True)}}
