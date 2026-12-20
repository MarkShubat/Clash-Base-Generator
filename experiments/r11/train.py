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
from rl.reactive import CHANNELS, Observer, advance, wait_allowed, wait_until
B=16
EVOLVE=os.getenv('EVOLVE_DEFENSE','0')=='1'
BONUS=float(os.getenv('HASTE_BONUS','.05'))
DURATION=int(os.getenv('HASTE_EPISODES','4096'))
INTERVAL=int(os.getenv('CHECK_INTERVAL','2048'))
if not 0<=BONUS<.5 or DURATION<0 or INTERVAL<0:raise ValueError('R11 settings')

def source_slot(turn,j):
    # Each of the eight jobs visits 12 champions, 5 mutations and 3 humans per 20 turns.
    k=(turn*7+j*3+turn//20)%20
    return 'champion' if k<12 else 'mutation' if k<17 else 'human'

def haste_rows(rec,amount):
    if not amount or rec['style'] not in ('policy','explore'):return {}
    orders=rec['trace'][0]['recipe']['orders']
    for i,o in enumerate(orders):
        if o['card']=='Endless Haste':return {i:amount}
    return {}

TASKS={'haste':('Endless Haste',1),'freeze':('Frost',1),'sparky':('Mega Sparky',1),'carts':('Siege Cart Squad',2)}
special=json.loads(os.environ.get('SPECIAL','{}'))
def required(style,phase,previous):
    if style not in TASKS:return None,0
    card,num=TASKS[style]
    if style=='sparky':return (card,num) if phase==0 else (None,0)
    if phase==1 and previous.count(card)<num:return card,num
    return None,0

def family_key(waves,costs,spells):
    def key(w):
        main=sorted(set(w)-set(spells),key=lambda c:(-costs[c]*w.count(c),c))[:2]
        return '+'.join(main)+'|'+','.join(sorted(c for c in w if c in spells))+'|cart'+str(min(2,w.count('Siege Cart Squad')))
    return '/'.join(map(key,waves))

def quality(entry):
    return tuple(x/max(1,entry.get('tries',1)) for x in entry.get('total',entry['score']))

MODES=('open','cap5','cap3','cap0')
CAP={'open':None,'cap5':5,'cap3':3,'cap0':0}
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
        self.cues=nn.Conv2d(CHANNELS-14,32,4,2,1,bias=False)
        self.pause=nn.Linear(96,1)
        nn.init.zeros_(self.cues.weight)
        nn.init.zeros_(self.pause.weight)
        nn.init.constant_(self.pause.bias,-2.5)
        self.context=nn.Linear(9,96,bias=False)
        nn.init.zeros_(self.context.weight)
    def forward(self,x,f,legal,spell,h=None,actions=None,batch=1):
        m=self.map(x[:,:10])+self.extra(x[:,10:14])+self.cues(x[:,14:])
        z=self.att(nn.functional.avg_pool2d(m,5).flatten(2).transpose(1,2))
        if f.shape[1]==self.n+17:
            context=self.context(f[:,3:12])
            f=torch.cat([f[:,:3],f[:,12:]],1)
        else:context=0
        z=(self.inp(torch.cat([z.flatten(1),f[:,3:]],1))+self.rule(f[:,:3])+context).tanh()
        y,h=self.mem(z.reshape(batch,-1,96),h)
        y=y.flatten(0,1)
        card,dx,dy,wait,tail=self.head(y).split([self.n,512,512,665,4],1)
        build=f[:,-1]>0
        def dist(logits):return Categorical(logits=logits,validate_args=False)
        cp=dist(card.masked_fill(~legal[:,:self.n],-1e8))
        gate=dist(torch.cat([torch.zeros_like(card[:,:1]),self.pause(y).masked_fill(~legal[:,self.n:],-1e8)],1))
        pause=gate.sample() if actions is None else actions[:,5]
        c=cp.sample() if actions is None else actions[:,0]
        loc=self.xy(m+self.bias(y)[:,:,None,None])[torch.arange(len(x),device=x.device),c].flatten(1)
        mask=x[:,0].flatten(1).bool()|spell[c,None]|build[:,None]
        pp=dist(loc.masked_fill(~mask,-1e8))
        other=dist(torch.cat([dx,dy]).reshape(2,len(x),512))
        wp=dist(wait-torch.log1p(torch.arange(665,device=x.device)/10))
        if actions is None:
            a=torch.cat([c[:,None],pp.sample()[:,None],other.sample().T,wp.sample()[:,None],pause[:,None]],1)
        else:a=actions
        use=(~build).float()
        drop=1-pause.float()
        lp=gate.log_prob(pause)+drop*(cp.log_prob(c)+use*(pp.log_prob(a[:,1])+other.log_prob(a[:,2:4].T).sum(0)))+use*wp.log_prob(a[:,4])
        return a,lp,tail,h,gate.entropy()+drop*(cp.entropy()+use*pp.entropy())+use*wp.entropy()

def image(b,hist):
    x=np.zeros((CHANNELS,50,50),np.float32)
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
    if hasattr(b,"observer"):b.observer.draw(x)
    x[5:8]=hist
    x[8]=np.arange(50)/49
    x[9]=x[8].T
    return x

def learn(net,opt,data,sp,archive,bonuses=None):
    if bonuses is None:
        bonuses=[{} for _ in data]
    # Replay only the auxiliary objective on old sequences.
    scores=[s for s,_,_ in data]
    ranks=[]
    for i in range(0,len(scores),2):
        j=i+2
        local=scores[i:j]
        for s in local:
            ranks.append(sum(int(s>t)-int(s<t) for t in local)/len(local))
    def batch(group,aux=False):
        size=max(len(rows) for rows,_,_ in group)
        flat=[];valid=[];targets=[]
        for rows,r,bonus in group:
            for i in range(size):
                flat.append(rows[min(i,len(rows)-1)])
                valid.append(i<len(rows))
                after=rows[min(i+4,len(rows)-1)][0]
                targets.append([r+bonus.get(i,0),after[0].mean(),after[3].mean(),after[4].mean()])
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
    fresh=[(rows,r,b) for (_,rows,_),r,b in zip(data,ranks,bonuses,strict=True)]
    for _ in range(3):
        random.shuffle(fresh)
        for i in range(0,len(fresh),4):batch(fresh[i:i+4])
    if archive:batch(random.sample(list(archive),4),True)
    archive.extend(fresh)
def restore(net,ck):
    import copy
    opt=torch.optim.Adam(net.parameters(),lr=.0003)
    old=copy.deepcopy(ck['opt'])
    model=dict(ck['model'])
    missing=[k for k in net.state_dict() if k not in model]
    if missing:
        assert missing in (['context.weight'],['cues.weight','pause.weight','pause.bias','context.weight'])
        ids=old['param_groups'][0]['params']
        assert len(ids)+len(missing)==len(list(net.parameters()))
        ids.extend(range(len(ids),len(ids)+len(missing)))
        for k in missing:model[k]=net.state_dict()[k]
    net.load_state_dict(model,strict=True)
    opt.load_state_dict(old)
    return opt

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
    path=Path(os.environ['R9_DIR'])
    from rl.terrain import pack,IDS,OPS,items,walls,ident,base as makebase,valid,library as loadboards,change,doc
    import copy
    active=json.loads(os.environ['DISTRICTS'])
    if not active or len(set(active))!=len(active) or not set(active)<=set(IDS):raise ValueError(active)
    hall=path.parents[1]/'hall_of_fame'
    for slug in IDS:(hall/slug/'validation').mkdir(parents=True,exist_ok=True)
    cp=path/'latest.pt'
    source=cp if cp.exists() else path.parent/'R8_quarry_v1/latest.pt'
    ck=torch.load(source,map_location='cpu',weights_only=True)
    assert names==ck['cards']
    net=Policy(n).to(device)
    opt=restore(net,ck)
    step=ck['step']
    origin=ck.get('r11Origin',step*B)
    print('R11 · специализации',special,flush=True)
    states=ck.get('districts',{})
    labels=MODES+('universal',)
    miner=names.index('Super Miner')
    boards={}
    def prepare(slug):
        train,hold=loadboards(slug,hall)
        base=makebase(slug)
        assert valid(slug,base)
        if ident(base) in hold:raise ValueError('Validation duplicates baseline: '+slug)
        if slug not in states:
            old=ck if slug=='golem_quarry' and 'districts' not in ck else {}
            pop=list(old.get('islands',[]))
            anchors=list(train.values()) or [base]
            while len(pop)<5:
                b=anchors[len(pop)%len(anchors)]
                pop.append(change(slug,b,'mixed',1000+len(pop)))
            states[slug]=dict(pop=pop,origin=copy.deepcopy(pop),wins=list(old.get('wins',[0]*3))+[0,0],
                elites={m:old.get('elites',{}).get(m,{}) for m in MODES},rounds=0,batches=0,
                donors=[row['doc'] for row in old.get('defense7',{}).get('bank',[])],
                history=[],stats={},records={},past=[],score=[],humanStats={})
        st=states[slug]
        for b in st['pop']:
            if not valid(slug,b) or ident(b) in hold:raise ValueError('Invalid or held-out champion '+slug)
        st['donors']=[b for b in st['donors'] if ident(b) not in hold]
        st['past']=[b for b in st['past'] if ident(b) not in hold]
        if 'r10Start' not in st:raise ValueError('Expected R10 checkpoint')
        if 'r11Start' not in st:
            st['r11Start']=step*B
            st['pairs']=[]
            st['history']=[]

        if train and st.get('r11Human') not in train:
            def difficulty(bid):
                stats=[v for k,v in st['humanStats'].items() if k.startswith(bid+'/') and k.endswith('_policy')]
                count=sum(v[0] for v in stats)
                return (sum(v[1] for v in stats)/count,sum(v[2] for v in stats)/count,bid) if count else (4,101,bid)
            st['r11Human']=min(train,key=difficulty)
        boards[slug]=(base,train,hold)
        print('R11 ·',slug,'· обучение',len(train),'· отложено',len(hold),'· замен',st['wins'],flush=True)
    # Preserve the inherited population even when the quarry is disabled.
    if 'districts' not in ck and 'golem_quarry' not in active:prepare('golem_quarry')
    for slug in active:prepare(slug)
    first_template=first
    print('R11 ·',device,'· старт',step*B,flush=True)
    workers=int(os.environ['R9_WORKERS'])
    with serve.ReplayPool(workers,worker_command=local_worker_command()) as pool, ThreadPoolExecutor(workers) as threads:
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
            condition=[float(('cap3' if mode=='cap0' else mode)==m) for m in MODES[:3]]+[float(mode=='cap0')]+[float(first['district']==v) for v in IDS.values()]
            trace=[]
            stats=Counter()
            memory=np.zeros((50,50),np.float32)
            hist=np.zeros((3,50,50),np.float32)
            state=hidden=None
            rows=[]
            rejected=hp=0
            def choose(x,legal,build,can_wait=False):
                nonlocal hidden
                if not legal.any():raise ValueError('no legal action')
                legal=np.append(legal,can_wait)
                f=np.array([*condition,*(counts/10),phase,clock,left[0]/250,left[1]/7,build],np.float32)
                x=x.astype(np.float16)
                a,p,_,hidden,_=net(torch.as_tensor(x[None],device=device).float(),torch.as_tensor(f[None],device=device),
                    torch.as_tensor(legal[None],device=device),sp,hidden)
                act=a[0].cpu().numpy()
                rows.append((x,f,legal,act,p.item()))
                return list(map(int,act))
            with engine.session(board,first,seed) as pre:
                preview=image(pre,hist)
            previous=[]
            for phase in (0,1):
                card,need=required(style,phase,previous)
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
                        if card and kind==int(card in cfg['spells']) and counts[names.index(card)]<need:
                            idx=names.index(card)
                            assert legal[idx]
                            legal[:]=False
                            legal[idx]=True
                        if style=='zero':legal[miner]=False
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
                previous=[o['card'] for o in orders]
                recipe=dict(name='r9',district=first['district'],orders=orders)
                check_cap(recipe,mode)
                assert army.spaces(recipe,cfg)==(cfg['troop_spaces'],cfg['spell_spaces'])
                with engine.session(board,recipe,seed,state) as b:
                    b.worker.delta=True
                    if b.pending:b.step(len(b.pending),borrow=True)
                    Observer(memory,stats).start(b)
                    initial_zone=set(b.reachable())
                    blocked=set()
                    while counts.sum() and not b.done:
                        clock=b.tick/b.end
                        x=image(b,hist)
                        for u,v in blocked:x[0,v,u]=0
                        legal=(counts>0)&(spell|bool(x[0].any()))
                        remaining=int(counts.sum())
                        c,pos,dx,dy,w,pause=choose(x,legal,0,wait_allowed(b,remaining))
                        if pause:
                            stats['waits']+=1
                            stats["requestedWaitTicks"]+=max(32,w)
                            tick=b.tick
                            advance(b,wait_until(b,remaining,max(32,w)),stats)
                            assert b.tick>tick or b.done
                            stats['waitTicks']+=b.tick-tick
                            continue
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
                        if not spell[c] and (u,y) not in initial_zone:stats['newZone']+=1
                        counts[c]-=1
                        hist[0]*=.85
                        hist[2 if spell[c] else 0,y,u]+=1
                        hist[1,y,u]=(c+1)/n
                        if len(b.sent)>1 and now-b.sent[-2][0]==1:stats['adjacent']+=1
                        delay=w
                        stop=min(b.tick+delay,b.end-int(counts.sum())-64)
                        if not b.done and counts.sum() and stop>b.tick:
                            stats['requestedDelay']+=stop-b.tick
                            tick=b.tick
                            advance(b,stop,stats)
                            stats['actualDelay']+=b.tick-tick
                    # No decisions left. Retain visible evidence until wave two.
                    while not b.done and b.tick<b.end and not phase:
                        b.step(min(b.end,b.tick+90),borrow=True)
                    if not b.done:b.step(b.end,borrow=True)
                    stats['trapTriggers']+=len(b.spent-b.observer.initialSpent)
                    stats['suspectedCells']=int(memory.sum())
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
                    preview[12:26]=0
            return (int(result['stars']),float(result['percent']),float(hp)),rows,rejected,dict(seed=seed,trace=trace,mode=mode,style=style,reactions=dict(stats))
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
        def select(slug):
            nonlocal first
            first=dict(first_template,district=IDS[slug])
            return states[slug],*boards[slug]
        dashboard_interval=float(os.getenv('DASHBOARD_MINUTES','5'))*60
        next_dashboard=0
        def save():
            nonlocal next_dashboard
            for district in active:
                st=states[district]
                write(district+'/defense_history.json',st['history'])
                write(district+'/pairs.json',st.get('pairs',[]))
                st['diversity']=dict(niches=len(st.get('niches',{})),depths={k:v['depth'] for k,v in st.get('branches',{}).items()},families={k:len(v) for k,v in st['elites'].items()})
            tmp=path/'latest.part'
            torch.save(dict(cards=names,model=net.state_dict(),opt=opt.state_dict(),step=step,r11Origin=origin,districts=states),tmp)
            tmp.replace(cp)
            write('metrics.json',dict(version=11,r11Origin=origin,evolve=EVOLVE,hasteBonus=BONUS,hasteEpisodes=DURATION,checkInterval=INTERVAL,special=special,workers=workers,episodes=step*B,start=last*B,seconds=round(time.monotonic()-start),
                active=active,results={s:{k:v for k,v in d.items() if k not in ('pop','past','origin','donors','elites','history','branches','niches','pairs')} for s,d in states.items()}))
            if os.environ.get('R9_MODE')=='train':
                try:
                    from rl.dashboard import snapshot,generate
                    write('live.json',snapshot(states,active,step*B,origin,EVOLVE,BONUS,DURATION))
                    if dashboard_interval>0 and time.monotonic()>=next_dashboard:
                        generate([path],path/'dashboard.html')
                        next_dashboard=time.monotonic()+dashboard_interval
                        print('R11 · dashboard.html ·',step*B,flush=True)
                except Exception as exc:
                    print('R11 · dashboard error',str(exc)[:160],flush=True)
        def replay(board,record):
            state=None
            for wave in record['trace']:
                with engine.session(board,wave['recipe'],record['seed'],state) as b:
                    b.worker.delta=True
                    if b.pending:b.step(len(b.pending),borrow=True)
                    for tick,card,x,y in wave['commands']:
                        if tick>b.tick:b.step(tick,borrow=True)
                        if b.tick!=tick or b.done or b.try_drop(Drop(card,x,y)) is None:return False
                    if not b.done:b.step(b.end,borrow=True)
                    actual=b.result()
                    if any(actual[k]!=wave['result'][k] for k in ('stars','percent','remaining','carry')):return False
                    state=dict(remaining=actual['remaining'],carry=actual['carry'])
            return True
        def assess(board,mode,seeds,template=None,detail=None):
            data=[]
            with torch.random.fork_rng(devices=[0] if device=='cuda' else []):
                for seed in seeds:
                    torch.manual_seed(32100+seed)
                    data.append(play((seed,board,mode,'archive' if template else 'policy',template)))
            if detail:
                top=max(data,key=lambda row:row[0])
                write(detail,dict(top[3],layout=board,score=top[0],episodes=B*step,
                     compositions=[[[o['card'] for o in wave['recipe']['orders']] for wave in row[3]['trace']] for row in data]))
            return summary(data)
        def rank(results):
            return tuple(sum(a[k] for a in results.values()) for k in ('clears','stars','pct'))
        def duel(slug,d,hold):
            turn=d['rounds'];i=turn%5
            d['rounds']+=1
            rng=random.Random(90500000+step)
            pop=d['pop'];parent=pop[i];label=labels[i]
            modes=MODES if i==4 else (label,)
            def panel(b,ms,start,count):
                return {m:assess(b,m,range(start,start+count)) for m in ms}
            seed=80000000+step*50
            ref=panel(parent,modes,seed,2)
            e=dict(step=step,island=label,ref=ref,trials=[],accepted=False)
            banned=set(hold)|{ident(b) for b in pop}
            contenders=[]
            branches=d.setdefault('branches',{})
            niches=d.setdefault('niches',{})
            line=branches.get(label,{})
            for slot in range(4):
                op=OPS[(turn//5+i+slot*3)%len(OPS)] if slot<2 else 'cross'
                bank=d['donors']
                source=rng.choice(bank) if slot==2 and bank and rng.random()<.5 else parent
                if slot==3:
                    source=line.get('board',parent)
                    op=rng.choice(('mixed','rebuild','cross')) if not line else 'mixed'
                donor=rng.choice(bank+pop+[x['board'] for x in niches.values()])
                for attempt in range(4):
                    child=change(slug,source,op,rng.randrange(2**31),donor)
                    key=ident(child)
                    if key in banned or not valid(slug,child):continue
                    banned.add(key)
                    score=panel(child,modes,seed,2)
                    row=dict(op=op,key=key,screen=score,wallMoves=len(walls(parent)-walls(child)))
                    if slot==3:
                        depth=line.get('depth',0)+1
                        row['depth']=depth
                        if depth>=4:branches.pop(label,None)
                        else:branches[label]=dict(depth=depth,board=child)
                    coords=[(a['x'],a['y']) for a in items(child)]
                    spread=sum(max(v)-min(v) for v in zip(*coords))//8
                    group=f'{label}/{spread}/{min(2,len(walls(parent)-walls(child))//4)}'
                    if group not in niches or list(rank(score))<niches[group]['rank']:
                        niches[group]=dict(board=child,rank=list(rank(score)))
                        if len(niches)>32:del niches[next(iter(niches))]
                    e['trials'].append(row)
                    contenders.append((rank(score),row,child))
                    bank.append(child)
                    if len(bank)>48:del bank[rng.randrange(len(bank)-12)]
                    break
            if contenders:
                score,row,child=min(contenders,key=lambda c:c[0])
                if score<rank(ref):
                    old=panel(parent,modes,seed+5,4);new=panel(child,modes,seed+5,4)
                    ok=rank(new)<rank(old)
                    e.update(candidate=row['key'],confirm=[old,new],guards={})
                    for m in MODES:
                        if not ok:break
                        if m in modes:a,b=old[m],new[m]
                        else:
                            a=assess(parent,m,range(seed+12,seed+14))
                            b=assess(child,m,range(seed+12,seed+14))
                            if b['stars']>a['stars'] or b['clears']>a['clears']:
                                a=assess(parent,m,range(seed+12,seed+18))
                                b=assess(child,m,range(seed+12,seed+18))
                        e['guards'][m]=[a,b]
                        if b['stars']>a['stars'] or b['clears']>a['clears']:ok=False
                    if ok:
                        d['past']=(d['past']+[parent])[-12:]
                        branches.pop(label,None);pop[i]=child;d['wins'][i]+=1;e['accepted']=True
                        write(slug+'/island_'+label+'.json',child)
            d['history']=(d['history']+[e])[-64:]
            write(slug+'/defense_history.json',[e for e in d['history'] if e['step']*B>d['r11Start']])
        def logbattle(slug,d,board,run,source,amount):
            score,_,_,rec=run
            mode,style=rec['mode'],rec['style']
            key=mode+'_'+style
            stat=d['stats'].setdefault(key,{})
            def add(k,n=1):stat[k]=stat.get(k,0)+n
            add('episodes');add('stars'+str(score[0]));add('damageSum',score[1])
            if rec['trace'][-1]['result']['hallDown']:add('hall')
            for k,v in rec['reactions'].items():add(k,v)
            waves=[]
            air={'Minion Squad','Rocket Balloon Squad','Skeleton Barrel Squad','InfernoDragon','Super Dragon','Flying Fortress'}
            for j,w in enumerate(rec['trace']):
                pre=str(j+1)+'/'
                cards=[o['card'] for o in w['recipe']['orders']]
                waves.append(cards)
                add(pre+'waves');add(pre+'damage',w['result']['percent'])
                if w['result']['hallDown']:add(pre+'hall')
                for c,v in Counter(cards).items():
                    add(pre+'count/'+c,v);add(pre+'used/'+c);add(pre+'space/'+c,v*costs[c])
                kinds={c in air for c in cards if c not in cfg['spells']}
                add(pre+('hybrid' if len(kinds)>1 else 'air' if True in kinds else 'ground'))
                commands=w['commands']
                if commands:
                    add(pre+'firstTick',commands[0][0]);add(pre+'lastTick',commands[-1][0])
            family=family_key(waves,costs,cfg['spells'])
            events={}
            for tag,(unit,num) in TASKS.items():
                loc=''.join(str(i+1) for i,w in enumerate(waves) if w.count(unit)>=num) or '0'
                events[tag]=loc
                add('pair/'+tag+'/'+loc)
            d['pairs']=(d.get('pairs',[])+[dict(step=step,board=ident(board),mode=mode,style=style,events=events,score=list(score),cards=waves,source=source,bonusRate=amount,bonusPaid=sum(haste_rows(rec,amount).values()),evolve=EVOLVE,human=ident(board) in boards[slug][1],runStart=last*B)])[-1024:]
            families=stat.setdefault('families',{})
            record=families.setdefault(family,[0,0,0])
            record[0]+=1;record[1]+=score[0];record[2]+=score[1]
            if len(families)>64:del families[min(families,key=lambda k:families[k][0])]
            bank=d['elites'][mode]
            entry=bank.get(family)
            if entry is None:
                entry=bank[family]=dict(score=list(score),waves=waves,total=[0.,0.,0.],tries=0)
            entry['total']=[a+b for a,b in zip(entry.get('total',entry['score']),score)]
            entry['tries']=entry.get('tries',1)+1
            if list(score)>entry['score']:entry.update(score=list(score),waves=waves)
            if len(bank)>96:
                mature=[k for k in bank if bank[k].get('tries',1)>=3]
                del bank[min(mature or list(bank)[:72],key=lambda k:quality(bank[k]))]
            bid=ident(board)
            group='all'
            if bid in boards[slug][1]:
                group='human'
                h=d['humanStats'].setdefault(bid+'/'+key,[0,0,0,0])
                for k,v in enumerate([1,score[0],score[1],int(score[0]==3)]):h[k]+=v
                if style=='policy':
                    mix=d.setdefault('humanFamilies',{}).setdefault(bid+'/'+mode,{})
                    mix[family]=mix.get(family,0)+1
                    if len(mix)>64:del mix[min(mix,key=mix.get)]
            label=group+'_'+key
            if list(score)>d['records'].get(label,[]):
                verified=replay(board,rec)
                if not verified:
                    add('replayMismatch')
                    return
                d['records'][label]=list(score)
                write(slug+'/best_'+label+'.json',dict(rec,layout=board,score=score,episodes=B*step,replayVerified=True))
        def report(slug,d,base,train,hold,final):
            sample=list(train.values()) or [base]
            targets={'human_'+ident(b)[:12]:b for b in sample}
            targets.update(dict(zip(labels,d['pop'])))
            if final:
                targets['baseline']=base
                targets.update({'validation_'+k[:12]:v for k,v in hold.items()})
                if d['past']:targets['past']=d['past'][0]
                for op in ('mixed','rebuild'):targets['new_'+op]=change(slug,base,op,120000000+step)
                shuffled=copy.deepcopy(sample[0])
                traps=[a for a in items(shuffled) if t.layout.definitions()[a['key']]['kind']=='trap']
                rng=random.Random(40)
                for a in traps:
                    b=rng.choice([b for b in traps if b['key']==a['key'] or
                        all(t.layout.definitions()[a['key']][k]==t.layout.definitions()[b['key']][k] for k in ('width','height'))])
                    for k in ('x','y'):a[k],b[k]=b[k],a[k]
                if valid(slug,shuffled):targets['traps']=shuffled
            panel={}
            for m in MODES:
                panel[m]={k:assess(b,m,range(710000,710004),
                    detail=slug+'/cap0_'+k+'.json' if m=='cap0' else None) for k,b in targets.items()}
                elite=d['elites'][m]
                if final and elite:
                    history=sorted(elite.values(),key=quality,reverse=True)
                    for h,entry in enumerate(history[:3]):
                        for index in (MODES.index(m),4):
                            panel[m][f'archive{h}_{labels[index]}']=assess(d['pop'][index],m,[620000,620001],entry['waves'])
                write(slug+'/strategies_'+m+'.json',elite)
            d['panelAt']=step*B
            d['panel']=panel
            d['humanWallMatches']={k:{bid:len(walls(b)&walls(ref)) for bid,ref in train.items()} for k,b in zip(labels,d['pop'])}
            d['wallChanges']={k:len(walls(a)-walls(b)) for k,a,b in zip(labels,d['origin'],d['pop'])}
            print('R11 ·',slug,'· %',[(m,next(iter(panel[m].values()))['pct']) for m in MODES],flush=True)
        def control(at):
            import copy
            state=random.getstate()
            npstate=np.random.get_state()
            was=net.training
            net.eval()
            try:
                for district in active:
                    st,baseline,humans,held=select(district)
                    excluded=set(humans)|set(held)|{ident(x) for x in st['pop']}
                    for kind,seed in [('fixed',710000),('fresh',810000+at*16)]:
                        for attempt in range(8):
                            board=pack(district,copy.deepcopy(items(baseline)),random.Random(seed+attempt))
                            if valid(district,board) and ident(board) not in excluded:break
                        else:raise RuntimeError('control layout '+district)
                        excluded.add(ident(board))
                        results={m:assess(board,m,[seed+100+i]) for i,m in enumerate(MODES)}
                        row=dict(at=at,kind=kind,board=ident(board),results=results)
                        st['checks']=(st.get('checks',[])+[row])[-64:]
            finally:
                net.train(was)
                random.setstate(state)
                np.random.set_state(npstate)
        archive=deque(maxlen=32)
        start=time.monotonic();last=step
        for slug in active:
            d,base,train,hold=select(slug)
            (path/slug).mkdir(exist_ok=True)
            for k,b in zip(labels,d['pop']):write(slug+'/island_'+k+'.json',b)
            with engine.session(base,first,304812) as check:
                drops=[drop for _,drop in check.schedule if drop.card not in cfg['spells']]
                cell=sorted(check.reachable())[0]
                for drop in drops[:3]:
                    if check.try_drop(Drop(drop.card,*cell)) is None:raise RuntimeError('rapid drop '+slug)
            print('R11 · проверка движка',slug,flush=True)
        duration=float(os.environ['R9_MINUTES'])*60
        while time.monotonic()-start<duration or step-last<len(active):
            slug=active[step%len(active)]
            d,base,train,hold=select(slug)
            turn=d['batches'];pop=d['pop'];people=list(train.values()) or [base]
            torch.manual_seed(11000+step);random.seed(step)
            jobs=[];layouts=[];sources=[]
            amount=BONUS if step*B-origin<DURATION else 0
            banned=set(hold)|set(train)|{ident(b) for b in pop}
            for j in range(8):
                mode=MODES[(j+turn)%4]
                style='policy' if j<4 else ('policy','explore','wild','archive','policy')[(turn+j)%5]
                elite=d['elites'][mode]
                tasks=special.get(slug,special.get('*',[]))
                if j==4 and tasks and os.environ['R9_MODE']=='train':style=tasks[(turn+turn//4)%len(tasks)]
                if style=='archive' and not elite:style='policy'
                source=source_slot(turn,j)
                board=pop[(turn+j+turn//5)%len(pop)]
                if source=='human':
                    if train:board=train[d['r11Human']]
                    else:source='champion'
                elif source=='mutation':
                    for trial in range(4):
                        child=change(slug,board,'mixed',9100000+step*32+j*4+trial)
                        if valid(slug,child) and ident(child) not in banned:
                            board=child
                            break
                    else:source='champion'
                sources.extend([source]*2)
                for _ in range(2):
                    template=min(random.sample(list(elite.values()),min(8,len(elite))),key=lambda a:a.get('tries',1))['waves'] if style=='archive' else None
                    jobs.append((2000000+B*step+len(jobs),board,mode,style,template))
                    layouts.append(board)
            if os.environ['R9_MODE']=='bench':
                results={}
                for nworkers in sorted(set([min(workers,k) for k in (2,4,8,16)])):
                    with ThreadPoolExecutor(nworkers) as ex:
                        torch.manual_seed(11000+step)
                        begin=time.monotonic()
                        trial=list(ex.map(play,jobs))
                        elapsed=time.monotonic()-begin
                        rejected=sum(int(x[2]) for x in trial)
                        results[nworkers]=dict(seconds=round(elapsed,3),episodes=len(trial),rejected=rejected)
                        print('R11 ·',nworkers,'workers',results[nworkers],flush=True)
                        write('benchmark.json',dict(district=slug,episodes=B*step,results=results))
                        del trial
                return
            data=list(threads.map(play,jobs))
            for board,run,source in zip(layouts,data,sources,strict=True):logbattle(slug,d,board,run,source,amount)
            learn(net,opt,[a[:3] for a in data],sp,archive,[haste_rows(a[3],amount) for a in data])
            step+=1;d['batches']+=1
            if EVOLVE and turn%2==1:duel(slug,d,hold)
            if INTERVAL and (step*B-origin)//INTERVAL>((step-1)*B-origin)//INTERVAL:
                save()
                control(step*B)
                d,base,train,hold=select(slug)
            d['recent']=(d.get('recent',[])+[dict(episodes=B*step,train={m:summary([a for a in data if a[3]['mode']==m]) for m in MODES})])[-32:]
            if turn%8==0:
                probe=train[d['r11Human']] if train else pop[0]
                fixed={m:assess(probe,m,range(610000,610004)) for m in MODES}
                d['fixed']=fixed
                d['fixedAt']=B*step
                d['fixedBoard']=ident(probe)
                score=list(rank(fixed))
                if score>d['score']:
                    d['score']=score
                    tmp=path/slug/'best.part'
                    torch.save(dict(model=net.state_dict(),cards=names,step=step),tmp)
                    tmp.replace(path/slug/'best.pt')
            if step==last+1 or step%2==0:
                print('R11 ·',B*step,slug,'· замен',d['wins'],flush=True)
                save()
        save()
        if os.environ.get('FINAL')!='1':return
        for slug in active:
            d,base,train,hold=select(slug)
            print('R11 · финальные проверки',slug,flush=True)
            report(slug,d,base,train,hold,True)
            save()
        print('Итог ·',B*step,flush=True)
if __name__=='__main__':run()
