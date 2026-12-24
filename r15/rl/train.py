import hashlib,json, os, sys, time, math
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
from rl import raid15 as raid
from rl.objective import paired,prior_window,record_result,MAX_FAILURE_WEIGHT,health,OBJECTIVE, reward, quality, panel_rank, prepare_district
from rl import perf, lab
if os.getenv('R15_NATIVE')=='1':
    from rl.fastreactive import Observer,advance
B=16
EVOLVE=os.getenv('EVOLVE_DEFENSE','0')=='1'
BONUS=float(os.getenv('HASTE_BONUS','0'))
DURATION=int(os.getenv('HASTE_EPISODES','4096'))
INTERVAL=int(os.getenv('CHECK_INTERVAL','1024'))
if BONUS!=0 or DURATION<0 or INTERVAL<0:raise ValueError('R15 settings')

def source_slot(turn,j):
    # Two human boards per four matched comparisons, rotate across caps.
    k=(j%4+turn//2+2*(j//4))%4
    return 'human' if k<2 else ('champion' if k==2 else 'mutation')

def haste_rows(rec,amount):
    if not amount or rec['style'] not in ('policy','explore'):return {}
    orders=rec['trace'][0]['recipe']['orders']
    for i,o in enumerate(orders):
        if o['card']=='Endless Haste':return {i:amount}
    return {}

TASKS={'haste':('Endless Haste',1),'freeze':('Frost',1),'sparky':('Mega Sparky',1),'carts':('Siege Cart Squad',2),'golem':('Mountain Golem',1),'air':('Super Dragon',2)}
special=json.loads(os.environ.get('SPECIAL','{}'))
def required(style,phase,previous):
    if style=='inferno':return ('InfernoDragon',1) if phase==0 else (None,0)
    if style=='air':return None,0
    if style not in TASKS:return None,0
    card,num=TASKS[style]
    if style in ('sparky','golem','haste'):return (card,num) if phase==0 else (None,0)
    if phase==1 and previous.count(card)<num:return card,num-previous.count(card)
    return None,0

def family_key(waves,costs,spells):
    def key(w):
        main=sorted(set(w)-set(spells),key=lambda c:(-costs[c]*w.count(c),c))[:2]
        return '+'.join(main)+'|'+','.join(sorted(c for c in w if c in spells))+'|cart'+str(min(2,w.count('Siege Cart Squad')))
    return '/'.join(map(key,waves))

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
    def forward(self,x,f,legal,spell,h=None,actions=None,batch=1,quick=False):
        if quick and perf.NEXT and x.device.type=="cpu":
            x=x.contiguous(memory_format=torch.channels_last)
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
        loc=perf.selected_xy(self,m,y,c) if quick else self.xy(m+self.bias(y)[:,:,None,None])[torch.arange(len(x),device=x.device),c].flatten(1)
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
        if quick:return a,lp,tail,h,None
        if actions is not None:
            with torch.no_grad():self.diag=(cp.entropy(),pp.entropy(),wp.entropy(),gate.entropy(),build)
        return a,lp,tail,h,gate.entropy()+drop*(cp.entropy()+use*pp.entropy())+use*wp.entropy()

def terrain_image(b):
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
    return x


def image(b,hist):
    if getattr(b.engine,'incremental',False):
        x=perf.terrain(b)
        if b.engine.zone_cache=='verify' and not np.array_equal(x,terrain_image(b)):
            raise RuntimeError('incremental terrain mismatch')
    else:
        x=terrain_image(b)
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

def learn(net,opt,data,sp,archive,targets15=None,rehearse=None):
    diagnostics=[]
    drift=[]
    returns=targets15 if targets15 is not None else paired([x[0] for x in data],[MAX_FAILURE_WEIGHT]*(len(data)//2))
    means={}
    def batch(group,aux=False,imitate=False):
        size=max(len(rows) for rows,_,_ in group)
        flat=[];valid=[];targets=[]
        lengths=[len(rows) for rows,_,_ in group]
        advantages=[]
        for rows,r,estimates in group:
            if estimates is not None:advantages.extend(estimates)
            for i in range(len(rows) if perf.FAST else size):
                flat.append(rows[min(i,len(rows)-1)][:5])
                valid.append(i<len(rows))
                after=rows[min(i+4,len(rows)-1)][0]
                if perf.FAST:
                    if id(after) not in means:
                        means[id(after)]=(after[0].mean(),after[3].mean(),after[4].mean())
                    targets.append([r,*means[id(after)]])
                else:
                    targets.append([r,after[0].mean(),after[3].mean(),after[4].mean()])
        def tensor(v):return torch.as_tensor(np.stack(v),device=sp.device)
        if perf.FAST:
            images=[]; ids={}; index=[]
            for row in flat:
                key=id(row[0])
                if key not in ids:
                    ids[key]=len(images)
                    images.append(row[0])
                index.append(ids[key])
            x=tensor(images)
            f,mask,a,old=map(tensor,list(zip(*flat))[1:])
        else:
            x,f,mask,a,old=map(tensor,zip(*flat))
        good=tensor(valid)
        target=tensor(targets).float()[good]
        if perf.FAST:
            lp,v,ent=perf.compact(net,x.float(),f,mask,sp,a,lengths,tensor(index),aux)
        else:
            _,lp,v,_,ent=net(x.float(),f,mask,sp,actions=a,batch=len(group))
        v=v[good]
        loss=nn.functional.mse_loss(v[:,1:],target[:,1:])
        if imitate:
            # Separate supervised objective. Never treat old actions as fresh PPO samples.
            loss=-.01*lp[good].mean()
        elif not aux:
            adv=tensor(advantages).float() if advantages else target[:,0]-v[:,0].detach()
            log_ratio=lp[good]-old.float()[good]
            ratio=log_ratio.exp()
            loss=loss-.001*ent[good].mean()+.4*(v[:,0]-target[:,0]).square().mean()
            loss-=torch.minimum(adv*ratio,adv*ratio.clamp(.8,1.2)).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        grad=nn.utils.clip_grad_norm_(net.parameters(),.6,error_if_nonfinite=True)
        if imitate:
            with torch.no_grad():
                for param in net.parameters():
                    if param.grad is not None:param.add_(param.grad,alpha=-.005)
        else:opt.step()
        if imitate:
            del net.diag
            return
        if aux and not perf.FAST:del net.diag
        if not aux:
            cards,xy,wait,gate,build=net.diag
            with torch.no_grad():
                def mean(x,m):return (x*m).sum()/m.sum().clamp_min(1)
                # Estimate drift on fresh actions only, before each minibatch update.
                # Keep raw sums so variable trajectory lengths do not bias the average.
                kl=ratio-1-log_ratio
                clipped=(ratio<.8)|(ratio>1.2)
                drift.append(torch.stack([v for subset in (build[good],~build[good])
                                          for v in ((kl*subset).sum(),(clipped & subset).sum(),subset.sum())]))
                deploy=good & ~build & (a[:,5]==0)
                diagnostics.append(torch.stack([loss.detach(),grad,adv.square().mean(),mean(cards,good & build & ~sp[a[:,0]]),mean(cards,good & build & sp[a[:,0]]),mean(xy,deploy),mean(wait,good & ~build),mean(gate,good & ~build),mean(torch.exp(lp),good)]).detach())
            del net.diag
    fresh=[(rows,r,lab.advantages([row[5] for row in rows],r) if lab.LEARN else None) for (_,rows,_),r in zip(data,returns,strict=True)]
    # Keep the archive order and downstream Python RNG stream on a two-pass run.
    for epoch in range(3):
        random.shuffle(fresh)
        if epoch>=perf.EPOCHS:continue
        for i in range(0,len(fresh),4):batch(fresh[i:i+4])
    if len(archive)>=4:batch(random.sample(list(archive),4),True)
    if rehearse:batch([(rehearse,0.,None)],imitate=True)
    archive.extend(fresh)
    result=dict(zip(('loss','grad','valueMSE','unitH','spellH','xyH','delayH','pauseH','jointP'),torch.stack(diagnostics).mean(0).tolist()))
    totals=torch.stack(drift).reshape(perf.EPOCHS,-1,2,3).sum(1).tolist()
    for epoch,parts in enumerate(totals,1):
        for stage,(kl,clipped,count) in zip(('Army','Battle'),parts):
            if count:
                result[f'kl{stage}{epoch}']=kl/count
                result[f'clip{stage}{epoch}']=clipped/count
    return result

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

def reset_return_head(net,opt):
    # Only tail[0] predicted the old pairwise rank. Preserve policy and auxiliary rows.
    with torch.no_grad():
        for param in (net.head.weight,net.head.bias):
            param[-4].zero_()
            for value in opt.state.get(param,{}).values():
                if torch.is_tensor(value) and value.shape==param.shape:
                    value[-4].zero_()


def run(pipe=None):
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
    profile=perf.Profile()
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
    if path.name not in ('R15_multi_v1','R15_bench'):
        raise ValueError('R15 requires a separate output directory')
    probe_count=perf.probe_batches(path,active)
    if (lab.SYSTEM or lab.LEARN or os.getenv('R15_NATIVE')=='1') and (not probe_count or device!='cpu' or not perf.FAST):
        raise ValueError('Lab requires isolated CPU probe')
    net=Policy(n).to(device)
    source=cp if cp.exists() or probe_count or os.getenv('R15_STABLE')=='1' else path.parent/'R13_multi_v1/latest.pt'
    if source.is_file():
        ck=torch.load(source,map_location='cpu',weights_only=True)
        if ck.get('schema')!=('R15-trapd-1' if source==cp else 'R13-trapd-1') or ck['cards']!=names:
            raise ValueError('Incompatible R15 checkpoint')
        if source==cp and ck.get('objective')!=OBJECTIVE:
            raise ValueError('R15 objective mismatch')
        opt=restore(net,ck)
        for group in opt.param_groups:group["lr"]=.00015
        if source!=cp:
            reset_return_head(net,opt)
            print('R15 · импорт R13',ck['step']*B,'· цель 3★ · окно 200',flush=True)
    else:
        raise FileNotFoundError(source)
    step=ck['step']
    origin=ck.get("r15Origin",step*B)
    states=ck['districts']
    defenses=json.loads((root/'rl/defenses.json').read_text())
    labels=MODES+('universal',)
    miner=names.index('Super Miner')
    boards={}
    def prepare(slug):
        train,hold=loadboards(slug,hall)
        base=makebase(slug)
        assert valid(slug,base)
        if ident(base) in hold:raise ValueError('Validation duplicates baseline: '+slug)
        if slug not in states:
            pop=copy.deepcopy(defenses[slug])
            if len(pop)!=5:raise ValueError(slug)
            states[slug]=dict(pop=pop,origin=copy.deepcopy(pop),wins=[0]*5,
                elites={m:{} for m in MODES},rounds=0,batches=0,donors=[],
                history=[],stats={},records={},past=[],score=[],humanStats={})
        st=states[slug]
        for b in st['pop']:
            if not valid(slug,b) or ident(b) in hold:raise ValueError('Invalid or held-out champion '+slug)
        st['donors']=[b for b in st['donors'] if ident(b) not in hold]
        st['past']=[b for b in st['past'] if ident(b) not in hold]
        if not train:raise ValueError('Missing human layouts: '+slug)
        prepare_district(st,step*B)
        st['catalog']=raid.catalog(hall/slug,ident,train)
        st['validation']=raid.catalog(hall/slug/'validation',ident,hold)
        if set(st['catalog'])!=set(train):raise ValueError('Missing names '+slug)

        if train and st.get('r15Human') not in train:
            def difficulty(bid):
                stats=[v for k,v in st['humanStats'].items() if k.startswith(bid+'/') and k.endswith('_policy')]
                count=sum(v[0] for v in stats)
                return (sum(v[1] for v in stats)/count,sum(v[2] for v in stats)/count,bid) if count else (4,101,bid)
            st['r15Human']=min(train,key=difficulty)
        boards[slug]=(base,train,hold)
        print('R15 ·',slug,'· обучение',len(train),'· отложено',len(hold),'· замен',st['wins'],flush=True)
    for slug in active:prepare(slug)
    first_template=first
    print('R15 ·',device,'· старт',step*B,flush=True)
    workers=int(os.environ['R9_WORKERS'])
    if pipe is not None:workers=1
    with lab.processes() as group, serve.ReplayPool(workers,worker_command=local_worker_command()) as pool, ThreadPoolExecutor(workers) as threads:
        engine=CapitalEngine(serve,pool,library,interval=True)
        spell=np.array([k in cfg['spells'] for k in names])
        sp=torch.as_tensor(spell,device=device)
        engine.profile=profile
        engine.incremental=perf.NEXT
        limit=int(os.getenv('R15_BATCH','1'))
        queue=perf.Decisions(net,sp,limit) if perf.FAST and limit>1 and device=='cuda' else None
        cache=os.getenv('R15_CACHE','off') if perf.FAST else 'off'
        engine.zone_cache=cache
        previews={}
        cost=np.array([costs[k] for k in names])
        air_mask=np.array([k in raid.AIR for k in names])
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
            def choose(*args):
                with profile.measure('network'):
                    return decide(*args)
            def decide(x,legal,build,can_wait=False):
                nonlocal hidden
                if not legal.any():raise ValueError('no legal action')
                legal=np.append(legal,can_wait)
                f=np.array([*condition,*(counts/10),phase,clock,left[0]/250,left[1]/7,build],np.float32)
                x=preview16 if build and perf.FAST else x.astype(np.float16)
                ft=torch.as_tensor(f[None],device=device)
                lt=torch.as_tensor(legal[None],device=device)
                if build and perf.FAST:
                    a,p,hidden=perf.recruit(net,features,ft,lt,hidden)
                else:
                    xt=torch.as_tensor(x[None],device=device).float()
                    if queue and not getattr(profile.local,'prefix',''):
                        a,p,hidden=queue.choose(xt,ft,lt,hidden)
                    else:
                        a,p,tail,hidden,_=net(xt,ft,lt,sp,hidden,quick=perf.FAST)
                act=a[0].cpu().numpy()
                if not perf.NEXT or not getattr(profile.local,'prefix',''):
                    row=(x,f,legal,act,p.item())
                    if lab.LEARN:
                        value=nn.functional.linear(hidden[-1],net.head.weight[-4:-3],net.head.bias[-4:-3]) if build else tail[:,0]
                        row+=(value.item(),)
                    rows.append(row)
                return list(map(int,act))
            key=json.dumps(board,sort_keys=True) if cache!='off' else None
            preview=previews.get(key)
            if preview is None or cache=='verify':
                with engine.session(board,first,seed) as pre:
                    actual=image(pre,hist)
                if preview is not None and not np.array_equal(preview,actual):
                    raise RuntimeError('preview mismatch')
                preview=actual
                if key is not None:previews[key]=actual
            previous=[]
            for phase in (0,1):
                if perf.FAST:
                    with profile.measure('network'):
                        preview16=preview.astype(np.float16)
                        features=perf.encode(net,torch.as_tensor(preview16[None],device=device).float())[1]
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
                        if phase==0 and kind==1 and style in ('sparky','golem') and not counts[names.index('Endless Haste')]:
                            legal[:]=False
                            legal[names.index('Endless Haste')]=True
                        if card and kind==int(card in cfg['spells']) and counts[names.index(card)]<need:
                            idx=names.index(card)
                            assert legal[idx]
                            legal[:]=False
                            legal[idx]=True
                        if style=='zero':legal[miner]=False
                        if style=='nopekka':legal[names.index('Super PEKKA')]=False
                        if style=='air' and kind==0 and phase==0 and 5*(cfg['troop_spaces']-left[0])<3*cfg['troop_spaces']:
                            legal &= air_mask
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
                    b.observer.registry=actors
                    b.observer.phase=phase
                    initial_zone=set(b.reachable())
                    blocked=set()
                    while counts.sum() and not b.done:
                        clock=b.tick/b.end
                        with profile.measure('image'):x=image(b,hist)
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
                        if not spell[c] and (u,y) not in initial_zone:
                            stats['newZone']+=1
                            dist=min((math.hypot(u-i,y-j) for i,j in initial_zone),default=0)
                            stats['maxDepth']=max(stats['maxDepth'],round(dist,2))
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
                    b.observer.finish(b.tick)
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
                        starSum=sum(s[0] for s in scores),pctSum=sum(s[1] for s in scores),hpSum=sum(s[2] for s in scores),
                        clears=sum(reward(s) for s in scores),peak=max(s[1] for s in scores),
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
            with profile.measure('save'):save_files()
            info=dict(start=last*B,end=step*B,elapsed=time.monotonic()-start,
                      seconds=profile.snapshot(),incremental=perf.NEXT,fast=perf.FAST,device=device,workers=workers,
                      fixed=perf.FIXED,interval=INTERVAL,cache=cache,ppoThreads=perf.PPO_THREADS,
                      compiled=os.getenv('R15_NATIVE')=='1',processBatches=group.batches,
                      fallback=group.failed,rehearsals=memory.count,frontierPairs=diverted,gae=lab.LEARN,
                      batch=limit if queue else 1,probeBatches=probe_count,ppoEpochs=perf.EPOCHS)
            write('perf.json',info)
            print('R15 perf',json.dumps(info),flush=True)
        def save_files():
            nonlocal next_dashboard
            for district in active:
                st=states[district]
                write(district+'/defense_history.json',st['history'])
                write(district+'/pairs.json',st.get('pairs',[]))
                st['diversity']=dict(niches=len(st.get('niches',{})),depths={k:v['depth'] for k,v in st.get('branches',{}).items()},families={k:len(v) for k,v in st['elites'].items()})
            tmp=path/'latest.part'
            torch.save(dict(schema='R15-trapd-1',objective=OBJECTIVE,cards=names,model=net.state_dict(),opt=opt.state_dict(),step=step,r15Origin=origin,districts=states),tmp)
            tmp.replace(cp)
            write('metrics.json',dict(version=15,objective=OBJECTIVE,r15Origin=origin,evolve=EVOLVE,hasteBonus=BONUS,hasteEpisodes=DURATION,checkInterval=INTERVAL,special=special,workers=workers,episodes=step*B,start=last*B,seconds=round(time.monotonic()-start),
                active=active,results={s:{k:v for k,v in d.items() if k not in ('pop','past','origin','donors','elites','history','branches','niches','pairs','clearWindow')} for s,d in states.items()}))
            if os.environ.get('R9_MODE')=='train':
                try:
                    from rl.dashboard import snapshot,generate
                    write('live.json',snapshot(states,active,step*B,origin,EVOLVE,BONUS,DURATION))
                    if dashboard_interval>0 and time.monotonic()>=next_dashboard:
                        generate([path],path/'dashboard.html')
                        next_dashboard=time.monotonic()+dashboard_interval
                        print('R15 · dashboard.html ·',step*B,flush=True)
                except Exception as exc:
                    print('R15 · dashboard error',str(exc)[:160],flush=True)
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
        def assess(*args,**kwargs):
            profile.local.prefix='control_'
            try:
                with profile.measure('assess'):return assess_one(*args,**kwargs)
            finally:profile.local.prefix=''
        def assess_one(board,mode,seeds,template=None,detail=None):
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
            write(slug+'/defense_history.json',[e for e in d['history'] if e['step']*B>d['r15Start']])
        def logbattle(slug,d,board,run,source,amount,target,window):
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
                if tag=='air':
                    loc=''.join(str(i+1) for i,w in enumerate(waves) if sum(costs[c] for c in w if c in raid.AIR)>=.6*cfg['troop_spaces']) or '0'
                else:loc=''.join(str(i+1) for i,w in enumerate(waves) if w.count(unit)>=num) or '0'
                events[tag]=loc
                add('pair/'+tag+'/'+loc)
            d['pairs']=(d.get('pairs',[])+[dict(step=step,board=ident(board),mode=mode,style=style,events=events,score=list(score),cards=waves,source=source,bonusRate=amount,bonusPaid=sum(haste_rows(rec,amount).values()),evolve=EVOLVE,human=ident(board) in boards[slug][1],runStart=last*B)])[-1024:]
            row=d['pairs'][-1]
            info=d['catalog'].get(row['board'],dict(name=source+'_'+row['board'][:10],default=False))
            row.update(**info,reward=reward(score),ppoTarget=target,windowN=window[0],windowWins=window[1],failureWeight=window[2],actions=hashlib.sha256(json.dumps([w['commands'] for w in rec['trace']]).encode()).hexdigest()[:20],seed=rec['seed'],waves=raid.behavior(rec,cfg['spells'],62.5),
                       reactions=rec['reactions'],rejected=int(run[2]),family=str(family))
            row['carry']=len(rec['trace'][0]['result']['carry']) if len(waves)>1 else 0
            row['verified']=bool(replay(board,rec)) if source=='human' and score[0]==3 else None
            record_result(d,row)
            if row['verified'] is not False:raid.archive(path,slug,d,board,row,rec)
            if source=='human':
                key14='/'.join((row['board'],mode,style))
                tally=d.setdefault('lifetime',{}).setdefault(key14,[0,0,0,0,0,None])
                tally[0]+=1
                tally[1]+=int(score[0]>=2)
                tally[2]+=int(score[0]==3 and row['verified'] is True)
                tally[3]+=score[1]
                if score[1]>tally[4]:tally[4:]=[score[1],rec['seed']-2000000+1]
            families=stat.setdefault('families',{})
            record=families.setdefault(family,[0,0,0])
            record[0]+=1;record[1]+=score[0];record[2]+=score[1]
            if len(families)>64:del families[min(families,key=lambda k:families[k][0])]
            bank=d['elites'][mode]
            entry=bank.get(family)
            if entry is None:
                entry=bank[family]=dict(score=list(score),waves=waves,total=[0.,0.,0.],tries=0,clears=0)
            entry['clears']+=reward(score)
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
            if source=='human' and row['default']:return
            label=group+'_'+key
            if list(score)>d['records'].get(label,[]):
                verified=row['verified'] if row['verified'] is not None else replay(board,rec)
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
            d['finalPanel']=panel
            d['humanWallMatches']={k:{bid:len(walls(b)&walls(ref)) for bid,ref in train.items()} for k,b in zip(labels,d['pop'])}
            d['wallChanges']={k:len(walls(a)-walls(b)) for k,a,b in zip(labels,d['origin'],d['pop'])}
            print('R15 ·',slug,'· %',[(m,next(iter(panel[m].values()))['pct']) for m in MODES],flush=True)
        def control(at):
            with profile.measure('control'):control_all(at)
        def control_all(at):
            import copy
            state=random.getstate()
            npstate=np.random.get_state()
            was=net.training
            net.eval()
            try:
                for district in active:
                    st,baseline,humans,held=select(district)
                    print('R15 · контроль',district,at,flush=True)
                    panel={}
                    for bid,info in sorted(st['catalog'].items(),key=lambda x:x[1]['name']):
                        name=info['name'].lower()
                        group='default' if info['default'] else 'tournament' if 'tournament' in name else 'other'
                        panel.setdefault(group,bid)
                    if held:panel['validation']=min(held)
                    pins=st.setdefault('pins',{})
                    for group,current in panel.items():
                        pool=held if group=='validation' else humans
                        if pins.get(group) not in pool:pins[group]=current
                        bid=pins[group]
                        target=(held if group=='validation' else humans)[bid]
                        results={m:assess(target,m,[825000+100*list(IDS).index(district)+i]) for i,m in enumerate(MODES)}
                        row=dict(at=at,kind=group,board=bid,results=results,seeds={m:825000+100*list(IDS).index(district)+i for i,m in enumerate(MODES)})
                        history=st.get('panel',[])+[row]
                        st['panel']=[x for x in history if x['at']==origin]+[x for x in history if x['at']!=origin][-124:]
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
        if pipe is not None:
            return lab.serve(pipe,net,play,select,previews,engine)
        memory=lab.Memory()
        diverted=0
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
            print('R15 · проверка движка',slug,flush=True)
        if os.getenv('R15_COMPARE')=='1':
            original=copy.deepcopy(net.state_dict())
            if not cp.exists():raise ValueError('Save R15 before comparing')
            old=torch.load(path.parent/'R13_multi_v1/latest.pt',map_location='cpu',weights_only=True)
            if old['step']*B!=origin:print('R15 · R13 изменился после импорта',origin,'→',old['step']*B,flush=True)
            if old['cards']!=names:raise ValueError('Card mismatch')
            comparison=dict(r13=old['step']*B,r15=step*B,rows=[])
            net.eval()
            for district in active:
                d,base,train,hold=select(district)
                for bid,board in sorted(train.items()):
                    for i,m in enumerate(MODES):
                        seed=920000+100*list(IDS).index(district)+i
                        row=dict(district=district,board=bid,mode=m,seed=seed)
                        for key,weights in [('R13',old['model']),('R15',original)]:
                            net.load_state_dict(weights,strict=True)
                            row[key]=assess(board,m,[seed])
                        comparison['rows'].append(row)
                write('comparison.json',comparison)
                print('R15 · сравнение',district,flush=True)
            for key in ['R13','R15']:
                rows=[row[key] for row in comparison['rows']]
                print('Итог',key,len(rows),sum(r['clears'] for r in rows),round(sum(r['pct'] for r in rows)/len(rows),2),flush=True)
            return
        if INTERVAL and not all(states[x].get('panel') for x in active) and os.environ['R9_MODE']=='train':
            print('R15 · стартовый контроль',step*B,flush=True)
            control(step*B)
            save()
        duration=float(os.environ['R9_MINUTES'])*60
        def keep_training():
            if probe_count:return step-last<probe_count
            return time.monotonic()-start<duration or step-last<len(active)
        while keep_training():
            slug=active[step%len(active)]
            d,base,train,hold=select(slug)
            turn=d['batches'];pop=d['pop'];people=list(train.values()) or [base]
            torch.manual_seed(11000+step);random.seed(step)
            jobs=[];layouts=[];sources=[]
            amount=BONUS if step*B-origin<DURATION else 0
            banned=set(hold)|set(train)|{ident(b) for b in pop}
            for j in range(8):
                mode=MODES[(j+turn)%4]
                style='policy' if j<4 else ('policy','policy','explore' if turn%2==0 else 'wild','archive' if turn%4==3 else 'policy')[j-4]
                elite=d['elites'][mode]
                tasks=special.get(slug,special.get('*',raid.PLAN))
                style=raid.task(slug,turn,j,tasks) or 'policy'
                if style=='archive' and not elite:style='policy'
                source=source_slot(turn,j)
                board=pop[(turn+j+turn//5)%len(pop)]
                if source=='human':
                    if train:
                        bid=raid.human_id(train,turn,MODES.index(mode),slug)
                        if lab.LEARN and style=='policy':
                            chosen=lab.frontier(train,bid,d.get('clearWindow',{}),mode,turn)
                            diverted+=int(chosen!=bid)
                            bid=chosen
                        board=train[bid]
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
                        print('R15 ·',nworkers,'workers',results[nworkers],flush=True)
                        write('benchmark.json',dict(district=slug,episodes=B*step,results=results))
                        del trial
                return
            if cache=='verify' and step>last and step-last==len(active):
                cache='on'
                engine.zone_cache=cache
            previews.clear()
            with profile.measure('rollout'):
                data=None
                if lab.SYSTEM and not group.failed:
                    try:data=group.collect(net,slug,jobs,cache,workers)
                    except (OSError,EOFError,TimeoutError) as exc:
                        group.failed=True
                        group.close()
                        print('R15 · fallback to threads',repr(exc),flush=True)
                if data is None:data=list(threads.map(play,jobs))
            prior=[]
            for i in range(0,len(data),2):
                _,board,mode,style,_=jobs[i]
                if jobs[i+1][1] is not board or jobs[i+1][2:4]!=(mode,style):
                    raise ValueError('unmatched training jobs')
                prior.append(prior_window(d,ident(board),mode,style) if sources[i]=='human'
                             else (0,0,MAX_FAILURE_WEIGHT))
            targets15=paired([a[0] for a in data],[x[2] for x in prior])
            for idx,(board,run,source,value) in enumerate(zip(layouts,data,sources,targets15,strict=True)):
                with profile.measure('log_replay'):logbattle(slug,d,board,run,source,amount,value,prior[idx//2])
            rehearsal=memory.take() if lab.LEARN else None
            if lab.LEARN:
                for record,run in zip(d['pairs'][-len(data):],data,strict=True):
                    memory.add((slug,record['board'],record['mode']),record,run[1])
            with profile.measure('ppo'):
                if perf.PPO_THREADS!=1:torch.set_num_threads(perf.PPO_THREADS)
                try:
                    diag=learn(net,opt,[a[:3] for a in data],sp,archive,targets15,rehearsal)
                    if device=='cuda':torch.cuda.synchronize()
                finally:
                    if perf.PPO_THREADS!=1:torch.set_num_threads(1)
            diag.update(positives=sum(reward(a[0]) for a in data),n=len(data),
                        progress=sum(0<abs(v)<.5 for v in targets15),
                        decisive=sum(abs(v)==.5 for v in targets15))
            step+=1;d['batches']+=1
            d['diagnostics']=(d.get('diagnostics',[])+[dict(at=step*B,**diag)])[-128:]
            if EVOLVE and turn%2==1:duel(slug,d,hold)
            checked=INTERVAL and (step*B-origin)//INTERVAL>((step-1)*B-origin)//INTERVAL
            if probe_count:checked=step-last==probe_count
            if checked:
                control(step*B)
                d,base,train,hold=select(slug)
            d['recent']=(d.get('recent',[])+[dict(episodes=B*step,train={m:summary([a for a in data if a[3]['mode']==m]) for m in MODES})])[-32:]
            if (turn+1)%perf.FIXED==0:
                probe=train[d['r15Human']] if train else pop[0]
                with profile.measure('fixed'):fixed={m:assess(probe,m,range(610000,610004)) for m in MODES}
                if d.get('fixedBoard')!=ident(probe):d['score']=[]
                d['fixed']=fixed
                d['fixedAt']=B*step
                d['fixedBoard']=ident(probe)
                score=panel_rank(fixed)
                if score>d['score']:
                    d['score']=score
                    tmp=path/slug/'best.part'
                    torch.save(dict(model=net.state_dict(),cards=names,step=step),tmp)
                    tmp.replace(path/slug/'best.pt')
            if checked or step==last+1 or step%2==0:
                if health(states,active)['alert']:
                    print('R15 · внимание · 0 трёшек за 256 эпизодов',flush=True)
                print('R15 ·',B*step,slug,'· прогресс',diag['progress'],'· 3★ в пакете',diag['positives'],'/',B,'· R15 +',B*step-origin,flush=True)
                save()
        if step%2 and step!=last+1 and not checked:save()
        if queue:queue.close()
        if os.environ.get('FINAL')!='1':return
        for slug in active:
            d,base,train,hold=select(slug)
            print('R15 · финальные проверки',slug,flush=True)
            report(slug,d,base,train,hold,True)
            save()
        print('Итог ·',B*step,flush=True)
if __name__=='__main__':run()
