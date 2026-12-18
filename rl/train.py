import json, os, sys, time, math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.distributions import Categorical
from rl.engine import CapitalEngine, Drop
from collections import deque,Counter
import random
B=16
MODES=('open','cap5','cap3')
CAP={'open':None,'cap5':5,'cap3':3}
def limits(mask,counts,miner,mode):
    cap=CAP[mode]
    if cap is not None and counts[miner]>=cap:mask[miner]=False
    return mask
def check_cap(recipe,mode):
    count=sum(o['card']=='Super Miner' for o in recipe['orders'])
    if CAP[mode] is not None and count>CAP[mode]:raise ValueError((mode,count))
    return count

class Policy(nn.Module):
    def __init__(self,n):
        super().__init__()
        self.map=nn.Sequential(nn.Conv2d(10,24,4,2,1),nn.SiLU(),nn.Conv2d(24,32,3,1,1),nn.SiLU(),nn.Conv2d(32,32,3,1,1),nn.SiLU())
        self.extra=nn.Conv2d(4,32,4,2,1)
        self.att=nn.TransformerEncoderLayer(32,4,64,dropout=0,batch_first=True)
        self.inp=nn.Linear(800+n+5,96)
        self.mem=nn.GRU(96,96,batch_first=True)
        self.head=nn.Linear(96,n+665+512+512+4)
        self.bias=nn.Linear(96,32)
        self.xy=nn.Sequential(nn.Conv2d(32,32,3,1,1),nn.SiLU(),nn.Conv2d(32,4*n,1),nn.PixelShuffle(2))
        self.n=n
        self.rule=nn.Linear(3,96,bias=False)
        nn.init.zeros_(self.rule.weight)
    def forward(self,x,f,legal,spell,h=None,actions=None,batch=1):
        m=self.map(x[:,:10])+self.extra(x[:,10:])
        z=self.att(nn.functional.avg_pool2d(m,5).flatten(2).transpose(1,2))
        z=(self.inp(torch.cat([z.flatten(1),f[:,3:]],1))+self.rule(f[:,:3])).tanh()
        y,h=self.mem(z.reshape(batch,-1,96),h)
        y=y.flatten(0,1)
        card,dx,dy,wait,tail=self.head(y).split([self.n,512,512,665,4],1)
        build=f[:,-1]>0
        def dist(logits):return Categorical(logits=logits,validate_args=False)
        cp=dist(card.masked_fill(~legal,-1e8))
        c=cp.sample() if actions is None else actions[:,0]
        loc=self.xy(m+self.bias(y)[:,:,None,None])[torch.arange(len(x),device=x.device),c].flatten(1)
        mask=x[:,0].flatten(1).bool()|spell[c,None]|build[:,None]
        pp=dist(loc.masked_fill(~mask,-1e8))
        other=dist(torch.cat([dx,dy]).reshape(2,len(x),512))
        wp=dist(wait-torch.log1p(torch.arange(665,device=x.device)/10))
        if actions is None:
            a=torch.cat([c[:,None],pp.sample()[:,None],other.sample().T,wp.sample()[:,None]],1)
        else:a=actions
        use=(~build).float()
        lp=cp.log_prob(c)+use*(pp.log_prob(a[:,1])+other.log_prob(a[:,2:4].T).sum(0)+wp.log_prob(a[:,4]))
        return a,lp,tail,h,cp.entropy()+use*(pp.entropy()+wp.entropy())

def image(b,hist):
    x=np.zeros((14,50,50),np.float32)
    cells=b.reachable()
    if cells:
        u,v=zip(*cells)
        x[0,v,u]=1
    pal=b.engine.cat['modes']['capital']
    for i,it in enumerate(b.request['board']['items']):
        d=pal[it['key']]
        if d['group']=='trap' or d.get('hidden') or i not in b.hp:continue
        u,v=it['x'],it['y']
        a=x[:,v:v+d['h'],u:u+d['w']]
        a[{'wall':1,'hall':2}.get(d['group'],3)]=1
        a[4]=math.log1p(b.hp[i])/16
        a[10]=it.get('level',1)/10
        import zlib
        a[11]=(zlib.crc32(it['key'].encode())%997)/997
    allies={r[0] for r in b.snapshot['actorVisualFrame'][1] if r[1]==0}
    for row in b.snapshot['actorFrame'][1]:
        if row[0] not in allies:continue
        u,v=row[2]//512-b.margin,row[3]//512-b.margin
        if 0<=u<50 and 0<=v<50:
            x[12,v,u]+=1
            if len(row)>=6:x[13,v,u]+=row[4]/max(row[5],1)
    x[5:8]=hist
    x[8]=np.arange(50)/49
    x[9]=x[8].T
    return x

def learn(net,opt,data,sp,archive):
    # Replay only the auxiliary objective on old sequences.
    scores=[s for s,_,_ in data]
    ranks=[]
    for i in range(0,len(scores),2):
        j=i+2
        local=scores[i:j]
        for s in local:
            ranks.append(sum(int(s>t)-int(s<t) for t in local)/len(local))
    def batch(group,aux=False):
        size=max(len(rows) for rows,_ in group)
        flat=[];valid=[];targets=[]
        for rows,r in group:
            for i in range(size):
                flat.append(rows[min(i,len(rows)-1)])
                valid.append(i<len(rows))
                after=rows[min(i+4,len(rows)-1)][0]
                targets.append([r,after[0].mean(),after[3].mean(),after[4].mean()])
        def tensor(v):return torch.as_tensor(np.stack(v),device=sp.device)
        x,f,mask,a,old=map(tensor,zip(*flat))
        good=tensor(valid)
        target=tensor(targets).float()[good]
        _,lp,v,_,ent=net(x.float(),f,mask,sp,actions=a,batch=len(group))
        v=v[good]
        loss=nn.functional.mse_loss(v[:,1:],target[:,1:])
        if not aux:
            adv=target[:,0]-v[:,0].detach()
            ratio=(lp[good]-old.float()[good]).exp()
            loss=loss-.001*ent[good].mean()+.4*(v[:,0]-target[:,0]).square().mean()
            loss-=torch.minimum(adv*ratio,adv*ratio.clamp(.8,1.2)).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(),.6,error_if_nonfinite=True)
        opt.step()
    fresh=[(rows,r) for (_,rows,_),r in zip(data,ranks)]
    for _ in range(3):
        random.shuffle(fresh)
        for i in range(0,len(fresh),4):batch(fresh[i:i+4])
    if archive:batch(random.sample(list(archive),4),True)
    archive.extend(fresh)
def run():
    root = Path(__file__).resolve().parents[1]
    repo = Path(os.environ["ENGINE"])
    sys.path[:0] = [str(root/"sim"),str(repo/"tools/village-viewer"),str(repo/"tools/clash-replay")]
    import two_attacks as t
    import serve
    from linux_runtime import local_worker_command
    from composition_library import local_catalogues
    folder=root/'scenarios/golem_quarry/baseline'
    base,first,second=[json.loads((folder/(k+'.json')).read_text()) for k in ('base','scenario','second')]
    library=local_catalogues(t.attack.NoPortraits())['capital']
    t.attack.allow_fractions(serve.native_trial)
    import army
    cfg=army.load()
    costs={k:v['spaces'] for k,v in cfg['units'].items()}|cfg['spells']
    names=sorted(costs)
    n=len(names)
    device='cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(1)
    torch.manual_seed(724)
    path=Path(os.environ['R6_DIR'])
    layouts=[base]
    hall=path.parents[1]/'hall_of_fame/golem_quarry'
    for file in sorted(hall.glob('*.json')):
        try:
            doc=json.loads(file.read_text())
            if t.layout.board_of(doc)[0]!='GolemQuarryDistrict' or t.layout.validate(doc) or t.layout.count_report(doc)[0]:
                raise ValueError('invalid layout')
            layouts.append(doc)
        except Exception as ex:print('R6 · пропуск',file.name,str(ex)[:100],flush=True)
    net=Policy(n).to(device)

    cp=path/'latest.pt'
    step=0
    import coevo, hashlib
    def identity(doc):
        items=t.layout.board_of(doc)[1]
        return hashlib.sha256(json.dumps(sorted(json.dumps(i,sort_keys=True) for i in items)).encode()).hexdigest()
    if len(layouts)<2: raise RuntimeError("Нет авторской базы в hall_of_fame/golem_quarry. R5 сохранён.")
    prev=path.parent/'R51_quarry_v1/latest.pt'
    ck=torch.load(cp if cp.exists() else prev,map_location='cpu',weights_only=True)
    assert names==ck['cards']
    is_old='rule.weight' not in ck['model']
    if is_old:ck['model']['rule.weight']=net.rule.weight.detach().cpu()
    net.load_state_dict(ck['model'])
    opt=torch.optim.Adam(net.parameters(),lr=.0003)
    if is_old:
        ck['opt']['param_groups'][0]['params'].append(len(list(net.parameters()))-1)
    opt.load_state_dict(ck['opt'])
    step=ck['step']
    target=ck.get('target',identity(layouts[1]))
    human=next(doc for doc in layouts[1:] if identity(doc)==target)
    if target==identity(base):raise ValueError('Авторская база совпадает с дефолтной')
    def child(parent,seed):
        rng=random.Random(seed)
        for _ in range(12):
            candidate=coevo.mutate_base(rng,parent,rng.choice([3,8,16]),rng.choice([2,4,6]))
            if candidate and identity(candidate) not in (identity(parent),target,identity(base)):return candidate
        raise RuntimeError("No valid mutation")
    def diverse(doc,seed):
        rng=random.Random(seed)
        items=[dict(x) for x in t.layout.board_of(doc)[1]]
        cat=t.layout.definitions()
        grid=t.layout.read_json(root/'district_topologies/golem_quarry_topology.json')['map']['cells']
        grass={(u,v) for v,row in enumerate(grid) for u,c in enumerate(row) if c=='grass'}
        def footprint(i):
            d=cat[i['key']]
            return {(i['x']+u,i['y']+v) for u in range(d['width']) for v in range(d['height'])}
        free=grass-set.union(*(footprint(i) for i in items))
        groups={}
        walls=[]
        for i in items:
            d=cat[i['key']]
            if i['key']=='Wall':walls.append(i)
            else:groups.setdefault((d['width'],d['height']),[]).append(i)
        for group in groups.values():
            rng.shuffle(group)
            for a,b in zip(group[::2],group[1::2]):
                if rng.random()<.55 and a['key']!=b['key']:
                    for k in ('x','y'):a[k],b[k]=b[k],a[k]
        pool=[i for i in items if i['key']!='Wall']
        hall=next(i for i in pool if i['key']=='District Hall')
        for i in [hall]+rng.sample(pool,min(18,len(pool)))+rng.sample(walls,min(20,len(walls))):
            old=footprint(i)
            allowed=free|old
            candidates=sorted(allowed)
            rng.shuffle(candidates)
            for u,v in candidates[:120]:
                candidate=footprint(dict(i,x=u,y=v))
                if candidate!=old and candidate<=allowed:
                    free=allowed-candidate
                    i.update(x=u,y=v)
                    break
        out=coevo.replace_items(doc,items)
        if t.layout.validate(out):raise ValueError('invalid diverse child')
        return out
    islands=ck.get('islands') or [child(base,880),child(human,881)]
    wins=ck.get('wins',[0,0])
    if len(islands)==2:
        islands=list(islands)+[diverse(human,99883)]
        wins=list(wins)+[0]
    best=ck.get('best',{}) if cp.exists() else {}
    elites=ck.get('elites',{m:{} for m in MODES})
    totals=ck.get('totals',{m:0 for m in MODES})
    miner=names.index('Super Miner')
    failed=ck.get('failed',{}) if cp.exists() else {}
    original=list(islands)
    import copy
    initial=copy.deepcopy(net.state_dict())
    seen=set()
    armies=[Counter(),Counter()]
    pairs=Counter()
    def signature(w):
        return tuple(sorted(Counter(o['card'] for o in w['recipe']['orders']).items()))

    print('R6 · цель',target[:10],'· островов 3',flush=True)
    print('R6 ·',device,'· баз',len(layouts),'· старт',step*B,flush=True)
    with serve.ReplayPool(2,worker_command=local_worker_command()) as pool, ThreadPoolExecutor(2) as threads:
        engine=CapitalEngine(serve,pool,library,interval=True)
        spell=np.array([k in cfg['spells'] for k in names])
        sp=torch.as_tensor(spell,device=device)
        cost=np.array([costs[k] for k in names])
        actors=serve.native_trial.registry(serve.DATABASE)[2]
        for k in names:
            if k not in engine.cards:raise ValueError('unknown card '+k)
        @torch.no_grad()
        def play(job):
            seed,board,mode,style,template=job
            rng=random.Random(seed)
            condition=[float(mode==m) for m in MODES]
            trace=[]
            hist=np.zeros((3,50,50),np.float32)
            state=hidden=None
            rows=[]
            rejected=hp=0
            def choose(x,legal,build):
                nonlocal hidden
                if not legal.any():raise ValueError('no legal action')
                f=np.array([*condition,*(counts/10),phase,clock,left[0]/250,left[1]/7,build],np.float32)
                x=x.astype(np.float16)
                a,p,_,hidden,_=net(torch.as_tensor(x[None],device=device).float(),torch.as_tensor(f[None],device=device),
                    torch.as_tensor(legal[None],device=device),sp,hidden)
                act=a[0].cpu().numpy()
                rows.append((x,f,legal,act,p.item()))
                return list(map(int,act))
            with engine.session(board,first,seed) as pre:
                preview=image(pre,hist)
            for phase in (0,1):
                counts=np.zeros(n,dtype=int)
                left=np.array([cfg['troop_spaces'],cfg['spell_spaces']])
                clock=0
                orders=[]
                preset=template[phase] if template and phase<len(template) else None
                # Exploration varies the available troop pool, always retaining a 5-space filler.
                subset=np.ones(n,dtype=bool)
                if style in ('explore','wild'):
                    subset=np.array([bool(spell[i]) or rng.random()<(.4 if style=='explore' else .22) for i in range(n)])
                    subset[miner]=False
                    subset[rng.choice(np.where((~spell)&(cost==5))[0].tolist())]=True
                for kind in (0,1):
                    while left[kind]:
                        legal=(spell==bool(kind))&(cost<=left[kind])
                        legal=limits(legal,counts,miner,mode)
                        if preset:
                            idx=names.index(preset[len(orders)])
                            if not legal[idx]:raise ValueError('invalid archive')
                            legal[:]=False
                            legal[idx]=True
                        elif style in ('explore','wild'):
                            legal &= subset
                            if style=='wild':
                                idx=rng.choice(np.flatnonzero(legal).tolist())
                                legal[:]=False
                                legal[idx]=True
                        c=choose(preview,legal,1)[0]
                        counts[c]+=1
                        left[kind]-=cost[c]
                        orders.append(dict(card=names[c],at=len(orders),x=35,y=36))
                recipe=dict(name='r6',district=first['district'],orders=orders)
                check_cap(recipe,mode)
                assert army.spaces(recipe,cfg)==(cfg['troop_spaces'],cfg['spell_spaces'])
                with engine.session(board,recipe,seed,state) as b:
                    b.worker.delta=True
                    if b.pending:b.step(len(b.pending),borrow=True)
                    blocked=set()
                    while counts.sum() and not b.done:
                        clock=b.tick/b.end
                        x=image(b,hist)
                        for u,v in blocked:x[0,v,u]=0
                        legal=(counts>0)&(spell|bool(x[0].any()))
                        c,pos,dx,dy,w=choose(x,legal,0)
                        y,u=divmod(pos,50)
                        card=names[c]
                        before=b.snapshot['actorFrame'][1]
                        now=b.tick
                        v=b.try_drop(Drop(card,u+(dx-256)/512,y+(dy-256)/512))
                        if v is None:
                            rejected+=1
                            if not spell[c]:blocked.add((u,y))
                            if rejected>=64:raise RuntimeError('64 rejected commands: '+card)
                            continue
                        if not spell[c]:
                            key=engine.cards[card][0]
                            members=library['units'].get(key,{}).get('members')
                            actor=members[0]['actor'] if members else key
                            frames=dict(actorFrames=[(now,before),(now+1,v['actorFrame'][1])],
                                        actorVisualFrames=[(now+1,v['actorVisualFrame'][1])])
                            rejected+=len(t.attack.rejected_deployments(frames,[(now,now,actor)],actors))
                        blocked.clear()
                        counts[c]-=1
                        hist[0]*=.85
                        hist[2 if spell[c] else 0,y,u]+=1
                        hist[1,y,u]=(c+1)/n
                        delay=w
                        stop=min(b.tick+delay,b.end-int(counts.sum())-64)
                        if not b.done and counts.sum() and stop>b.tick:b.step(stop,borrow=True)
                    if not b.done:b.step(b.end,borrow=True)
                    result=b.result()
                    hall_index=next(i for i,item in enumerate(b.request['board']['items']) if item['key']=='District Hall')
                    result['hallDown']=not bool(result['remaining'][hall_index])
                    trace.append(dict(recipe=recipe,commands=[[tick,d.card,d.x,d.y] for tick,d in b.sent],
                                      result=result,unused=int(counts.sum())))
                    if counts.sum() and result['percent']!=100:raise RuntimeError('unfinished inventory')
                    if phase:
                        v=b.snapshot
                        sides={row[0]:row[1] for row in v['actorVisualFrame'][1]}
                        hp=sum(row[4] for row in v['actorFrame'][1] if len(row)>4 and sides.get(row[0])==0 and row[4]>0)
                    if result['percent']==100:break
                    state=dict(remaining=result['remaining'],carry=result['carry'])
                    hist[:2]=0
                    preview=image(b,hist)
                    preview[12:]=0
            return (int(result['stars']),float(result['percent']),float(hp)),rows,rejected,dict(seed=seed,trace=trace,mode=mode,style=style)
        def summary(data):
            scores=[d[0] for d in data]
            return dict(n=len(data),maxMiners=max(check_cap(w['recipe'],d[3]['mode']) for d in data for w in d[3]['trace']),
                        first=round(sum(d[3]['trace'][0]['result']['percent'] for d in data)/len(data),2),
                        hall1=sum(d[3]['trace'][0]['result']['hallDown'] for d in data),
                        hall2=sum(d[3]['trace'][-1]['result']['hallDown'] for d in data),
                        pct=round(sum(s[1] for s in scores)/len(data),2),
                        stars=round(sum(s[0] for s in scores)/len(data),3),
                        clears=sum(s[1]==100 for s in scores),peak=max(s[1] for s in scores),
                        rejected=sum(d[2] for d in data))
        def write(name,obj):
            p=path/name
            tmp=p.with_suffix('.part')
            tmp.write_text(json.dumps(obj,separators=(',',':'),ensure_ascii=False))
            tmp.replace(p)
        def save(name='latest'):
            tmp=path/(name+'.part')
            torch.save(dict(cards=names,model=net.state_dict(),opt=opt.state_dict(),step=step,
                       islands=islands,wins=wins,target=target,best=best,failed=failed,elites=elites,totals=totals),tmp)
            tmp.replace(path/(name+'.pt'))
        def replay(record):
            state=None
            for wave in record['trace']:
                with engine.session(human,wave['recipe'],record['seed'],state) as b:
                    b.worker.delta=True
                    if b.pending:b.step(len(b.pending),borrow=True)
                    for tick,card,x,y in wave['commands']:
                        if tick>b.tick:b.step(tick,borrow=True)
                        if b.tick!=tick or b.done or b.try_drop(Drop(card,x,y)) is None:return False
                    if not b.done:b.step(b.end,borrow=True)
                    actual=b.result()
                    if any(actual[k]!=wave['result'][k] for k in ('stars','percent','remaining','carry')):return False
                    state=dict(remaining=actual['remaining'],carry=actual['carry'])
            return actual['percent']==100 and actual['stars']==3
        def capture(data,source,mode):
            if not data:return
            for score,_,reject,record in data:
                if score[0]>=3:continue
                for label,key in [('stars',list(score)),('damage',[score[1],score[0]])]:
                    label=mode+'_'+label
                    if key>failed.get(label,[]):
                        write('mark_'+label+'.json',dict(record,layout=human,source=source,checkpointEpisodes=B*step,rejected=reject))
                        failed[label]=key
            if (path/('first_mark_'+mode+'.json')).exists():return
            for idx,(score,_,reject,record) in enumerate(data):
                if score[0]!=3 or score[1]!=100:continue
                record.update(layout=human,checkpointEpisodes=B*step,source=source,rejected=reject,
                              boardHash=target,engine='19.32.4',nativeTicks=True)
                if not replay(record):
                    write('unconfirmed.json',record)
                    print('R6 · 3★ требует проверки повтора',flush=True)
                    continue
                save('first_mark_'+mode)
                write('first_mark_'+mode+'.json',record)
                print('R6 · ПЕРВАЯ 3★ НА БАЗЕ МАРКА · повтор совпал',mode,'· seed',record['seed'],flush=True)
                break
        def assess(board,mode,seeds):
            data=[]
            for seed in seeds:
                torch.manual_seed(32100+seed)
                data.append(play((seed,board,mode,'policy',None)))
            if board is human:capture(data,'validation',mode)
            return summary(data)
        def rank(m):
            return [m['clears'],m['stars'],m['pct']]
        def remember(d):
            score,_,_,record=d
            bank=elites[record['mode']]
            waves=[[o['card'] for o in w['recipe']['orders']] for w in record['trace']]
            # Two most prominent troop types by housing space, in each attack.
            family='/'.join('+'.join(sorted(sorted(set(w)-set(cfg['spells']),key=lambda c:(-costs[c]*w.count(c),c))[:2])) for w in waves)
            entry=bank.get(family)
            if not entry or list(score)>entry['score']:
                bank[family]=dict(score=list(score),waves=waves)
            if len(bank)>64:del bank[min(bank,key=lambda k:bank[k]['score'])]
        def persist():
            save()
            info.update(episodes=B*step,seconds=round(time.monotonic()-start),wins=wins,
                        firstMark={m:(path/('first_mark_'+m+'.json')).exists() for m in MODES},
                        variants=len(seen),families={m:len(elites[m]) for m in MODES},
                        totalTraining=totals,best=best,bestMiss=failed)
            write('metrics.json',info)
        def panel():
            cur={}
            for m in MODES:
                a=assess(human,m,range(810001,810009,2))
                cur[m]=a
                if rank(a)>best.get(m,[]):
                    best[m]=rank(a)
                    save('best_'+m)
            print(step*B,'· Марк · без лимита / 5 / 3',*(str(a['clears'])+'/4 '+str(a['pct'])+'%' for a in cur.values()),flush=True)
            return cur
        def cross(a,b,seed):
            # Import a spatial cluster of defenses, matching footprints.
            rng=random.Random(seed)
            items=[dict(i) for i in t.layout.board_of(a)[1]]
            donor=t.layout.board_of(b)[1]
            cat=t.layout.definitions()
            def size(it):
                d=cat[it['key']]
                return d['width'],d['height']
            u,v=rng.randrange(50),rng.randrange(50)
            used=set()
            for src in sorted(donor,key=lambda x:(x['x']-u)**2+(x['y']-v)**2)[:32]:
                if src['key']=='Wall':continue
                candidates=[j for j,x in enumerate(items) if j not in used and x['key']==src['key']]
                slots=[j for j,x in enumerate(items) if j not in used and x['key']!='Wall' and size(x)==size(src)]
                if not candidates or not slots:continue
                i=rng.choice(candidates)
                j=min(slots,key=lambda j:(items[j]['x']-src['x'])**2+(items[j]['y']-src['y'])**2)
                for k in ('x','y'):items[i][k],items[j][k]=items[j][k],items[i][k]
                used.add(i)
            out=coevo.replace_items(a,items)
            return out if not t.layout.validate(out) and identity(a)!=identity(out) else child(a,seed)
        def evolve():
            i=(step//8)%3
            mode=MODES[i]
            salt=340000+step
            op=(step//24)%3
            parent=islands[i]
            challenger=[lambda:child(parent,salt),lambda:diverse(parent,salt),
                        lambda:cross(parent,islands[(i+1)%3],salt)][op]()
            seeds=range(50000000+step*10,50000004+step*10)
            old=assess(parent,mode,seeds)
            new=assess(challenger,mode,seeds)
            accept=rank(new)<rank(old)
            if accept:
                # Check both other rule sets for lost resistance to clears.
                for other in MODES:
                    if other==mode:continue
                    a=assess(parent,other,seeds[:2])
                    b=assess(challenger,other,seeds[:2])
                    if b['clears']>a['clears']:accept=False;break
            if accept:
                islands[i]=challenger
                wins[i]+=1
            info['duel']=dict(mode=mode,op=op,parent=old,child=new,accepted=accept)
        archive=deque(maxlen=64)
        start=time.monotonic()
        last=step
        info=dict(target=target,device=device,start=B*step)
        save('start')
        info['startPanel']=panel()
        persist()
        duration=float(os.environ['R6_MINUTES'])*60
        while time.monotonic()-start<duration or step==last:
            torch.manual_seed(11000+step)
            random.seed(step)
            jobs=[]
            for j in range(8):
                p=step*8+j
                # 6/3/3 standard pairs, 5 exploration, 2 wild, 1 archive per 20 pairs.
                slot=(p*7)%20
                if slot<12:
                    mode='open' if slot<6 else ('cap5' if slot<9 else 'cap3')
                    style='policy'
                else:
                    mode=MODES[(p//20+slot)%3]
                    style='explore' if slot<17 else ('wild' if slot<19 else 'archive')
                if style=='archive' and not elites[mode]:style='explore'
                if j<2:board=human
                elif j<5:board=islands[(j-2+step)%3]
                elif j==5 and step%2==0:board=base
                else:
                    board=diverse([base,human,*islands][(step+j)%5],110000000+p)
                    seen.add(identity(board))
                for _ in range(2):
                    template=random.choice(list(elites[mode].values()))['waves'] if style=='archive' else None
                    jobs.append((2000000+B*step+len(jobs),board,mode,style,template))
            data=list(threads.map(play,jobs))
            info['train']={}
            for mode in MODES:
                batch=[d for d in data if d[3]['mode']==mode]
                totals[mode]+=len(batch)
                if batch:info['train'][mode]=summary(batch)
                capture([d for d in data[:4] if d[3]['mode']==mode],'training',mode)
            for d in data:remember(d)
            learn(net,opt,[d[:3] for d in data],sp,archive)
            step+=1
            if step%8==0:evolve()
            if step%16==0:info['fixed']=panel()
            if step==last+1 or step%4==0:persist()
        persist()
        info['fixed']=panel()
        fresh={}
        seeds=range(70000000+step*20,70000000+step*20+8)
        tests=[diverse(doc,140000000+step*5+j) for j,doc in enumerate([human,base,*islands][:4])]
        for i,m in enumerate(MODES):
            result=dict(mark=assess(human,m,seeds),default=assess(base,m,seeds[:4]))
            result['islands']=[assess(d,m,seeds) for d in islands]
            result['wide']=[assess(d,m,seeds[j*2:j*2+2]) for j,d in enumerate(tests)]
            order=sorted(range(3),key=lambda j:rank(result['islands'][j]))
            result['order']=order
            write('defense_'+m+'.json',islands[order[0]])
            write('strategies_'+m+'.json',elites[m])
            fresh[m]=result
            print('R6 ·',m,'· Марк',result['mark']['clears'],'/8',result['mark']['pct'],'% · острова /8',
                  [a['clears'] for a in result['islands']],'· новые',sum(a['clears'] for a in result['wide']),'/8',flush=True)
        info['fresh']=fresh
        persist()
        # Cross-check the starting and final policies on both generations, same seeds.
        def compare():
            return {m:[assess(d,m,seeds[:4]) for d in [original[i],islands[i]]] for i,m in enumerate(MODES)}
        info['crossEnd']=compare()
        end_weights=copy.deepcopy(net.state_dict())
        net.load_state_dict(initial)
        info['crossStart']=compare()
        net.load_state_dict(end_weights)
        persist()
        print('Итог ·',step*B,'· замен',wins,'· Марк 3★',info['firstMark'],flush=True)
if __name__=='__main__':run()
