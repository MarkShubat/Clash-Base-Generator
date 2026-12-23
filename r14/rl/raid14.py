"""Pure helpers shared by R14 training, offline tests and report generation."""
import json,hashlib,math,random,re
from collections import Counter
from pathlib import Path
AIR={'Minion Squad','Rocket Balloon Squad','Skeleton Barrel Squad','InfernoDragon','Super Dragon','Flying Fortress'}
PLAN=dict(sparky=6,golem=5,air=5,freeze=4,haste=4,carts=3,nopekka=3)
def task(district,turn,j,plan):
    # Eight matched jobs per turn. Shuffle each 100-job cycle independently.
    n=8*turn+j
    cycle,index=divmod(n,100)
    weights=dict(plan)
    if district=='dragon_cliffs' and weights.get('air',0)>=3:
        weights['air']-=3
        weights['inferno']=weights.get('inferno',0)+3
    slots=[k for k,v in weights.items() for _ in range(v)]
    if len(slots)>100:raise ValueError(weights)
    slots+=[None]*(100-len(slots))
    random.Random(f'r13/{district}/{cycle}').shuffle(slots)
    return slots[index]

def human_id(ids,turn,mode_index,district):
    # Each cap visits each board once per cycle, independent of filename order.
    cycle,i=divmod(turn,len(ids))
    pool=sorted(ids)
    random.Random(f'{district}/{mode_index}/{cycle}').shuffle(pool)
    return pool[i]

def catalog(folder,ident,allowed):
    result={}
    for p in sorted(folder.glob('*.json')):
        try:key=ident(json.loads(p.read_text(encoding='utf-8-sig')))
        except (ValueError,KeyError,TypeError,IndexError):continue
        if key in allowed:
            result[key]=dict(name=p.stem,default=bool(re.search(r'(^|[_ -])default([_ -]|$)',p.stem,re.I)))
    return result

def behavior(rec,spells,tps):
    out=[]
    for w in rec['trace']:
        r=w['result']
        times=[round(t/tps,3) for t,c,x,y in w['commands'] if c not in spells]
        out.append(dict(stars=int(r['stars']),pct=float(r['percent']),hall=bool(r['hallDown']),
            last=max(times,default=None),early=[sum(t<=s for t in times) for s in (5,10,30)],
            rapid=sum(b-a<=1 for a,b in zip(times,times[1:])),unused=int(w['unused'])))
    return out

def archive(path,slug,d,board,row,rec):
    if row['source']!='human':return
    bid=row['board']
    key=bid+'/'+row['mode']
    score=row['score']
    won=score[0]==3
    if row['default'] and not won:return
    root=path/slug/'replays'/key
    slots=d.setdefault('replays',{}).setdefault(key,{})
    first=row['waves'][0]
    rank=[first['stars'],first['pct'],score[2]]
    family='|'.join(','.join(sorted(set(w))) for w in row['cards'])
    slot=None
    if row['default']:
        if 'best' not in slots or rank>slots['best']['rank']:slot='best'
    else:
        if won and 'first' not in slots:slot='first'
        else:
            choices=[k for k in slots if k!='first']
            slot=next((k for k in choices if slots[k]['family']==family),None)
            if not slot:
                slot=str(len(choices)) if len(choices)<5 else min(choices,key=lambda k:slots[k]['score'])
            if slot in slots and slots[slot]['score']>=score:return
    if slot is None:return
    root.mkdir(parents=True,exist_ok=True)
    dest=root/(slot+'.json')
    tmp=dest.with_suffix('.part')
    payload=dict(version=14,layout=board,pair=row,record=rec)
    tmp.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':'),default=lambda x:x.tolist()))
    tmp.replace(dest)
    slots[slot]=dict(seed=row['seed'],rank=rank,family=family,score=score,file=str(dest.relative_to(path)))
