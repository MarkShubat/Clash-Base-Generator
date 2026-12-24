"""R8 visible battle cues. No hidden target IDs or future timer data."""
import numpy as np

CHANNELS = 27
POLL = 12
RESERVE = 64

def cell(b, x, y):
    u,v = x//512-b.margin, y//512-b.margin
    return (v,u) if 0<=u<50 and 0<=v<50 else None

def actors(b):
    visual={r[0]:r for r in b.snapshot['actorVisualFrame'][1]}
    out={}
    for ident,kind,x,y,hp,full in b.snapshot['actorFrame'][1]:
        row=visual.get(ident)
        p=cell(b,x,y)
        if p is not None and row and row[1] in (0,1) and hp>0:
            out[ident]=(row[1],kind,p,hp/max(1,full),int(row[-1]>=0 and row[-1]&1))
    return out

def visible_buildings(b):
    pal=b.engine.cat['modes']['capital']
    return {i for i in b.hp if pal[b.request['board']['items'][i]['key']]['group']!='trap'
            and not pal[b.request['board']['items'][i]['key']].get('hidden')}

class Observer:
    def __init__(self, memory, stats):
        self.memory,self.stats=memory,stats
        self.shots={}
        self.beams=set()
        self.motion={}
        self.events=set()
        self.hit=set()
        self.seen={}
        self.registry={}
        self.phase=0
        self.lastBurst=-1000

    def finish(self,tick):
        for key,(name,start) in self.seen.items():
            self.stats['aliveTicks/'+name]+=max(0,tick-start)


    def start(self,b):
        self.units=actors(b)
        self.previousHP=b.hp
        self.structures=visible_buildings(b)
        self.baseline=set(b.spent)
        self.initialSpent=set(b.spent)
        # Item indices and visibility flags stay fixed throughout this battle.
        pal=b.engine.cat['modes']['capital']
        self.visible={i for i,item in enumerate(b.request['board']['items'])
                      if pal[item['key']]['group']!='trap' and not pal[item['key']].get('hidden')}
        b.observer=self

    def sample(self,b):
        new=actors(b)
        old=self.units
        added=new.keys()-old.keys()
        lost=old.keys()-new.keys()
        for i in added:
            self.events.add('enemy' if new[i][0] else 'spawn')
            side,kind=new[i][:2]
            name=self.registry.get(kind,'').removeprefix('capital:')
            if name in ('Mega Sparky','Mountain Golem','Super PEKKA','InfernoDragon','Defensive Super Dragon'):
                self.seen[i]=(name,b.tick)
                self.stats['seen/'+name]+=1
            if side==0:self.stats['spawned']+=1
        for i in lost:
            if old[i][0]==0 and b.tick<=313:self.stats['earlyLoss']+=1
            if i in self.seen:
                name,start=self.seen.pop(i)
                self.stats['aliveTicks/'+name]+=b.tick-start
                self.stats['lost/'+name]+=1
                if self.phase==0 and name=='Defensive Super Dragon':self.stats['dragonLoss1']+=1
        structures=self.visible.intersection(b.hp)
        if not self.structures.issubset(structures):self.events.add('building')
        self.structures=structures
        if lost:self.events.add('loss')
        groups={}
        damaged=[]
        for ident,(side,kind,p,hp,air) in old.items():
            if side:continue
            current=new.get(ident)
            if current is None or current[3]<hp:damaged.append(p)
            if current is not None and groups.setdefault(p,current[2])!=current[2]:
                self.events.add('split')
        self.hit.update(damaged)
        # Proxy for a visible explosion: only remember the allied casualty cell,
        # never a trap's stored location, type, ID or untriggered state.
        for i in b.spent-self.baseline:
            if not 0<=i<len(b.request['board']['items']):continue
            item=b.request['board']['items'][i]
            if b.engine.cat['modes']['capital'][item['key']]['group']!='trap':continue
            for y,x in damaged:
                if max(abs(y-item['y']),abs(x-item['x']))<=3:
                    self.memory[y,x]=1
                    self.events.add('blast')
        self.baseline=set(b.spent)
        # Diagnostic only. Count abrupt nearby losses, never infer an exact shot.
        if b.tick-self.lastBurst>=220:
            sparky=[new[i][2] for i,(name,_) in self.seen.items() if name=='Mega Sparky' and i in new]
            if sparky:
                for j in self.structures | (self.previousHP.keys()-b.hp.keys()):
                    before=self.previousHP.get(j,0)
                    if not before or b.hp.get(j,0)>.5*before:continue
                    obj=b.request['board']['items'][j]
                    if any((obj['y']-y)**2+(obj['x']-x)**2<=64 for y,x in sparky):
                        self.stats['nearSparkyBurst']+=1
                        self.lastBurst=b.tick
                        break
        self.previousHP=b.hp
        self.units=new
        # All frames contribute wakeups. Only the final motion is drawn.
        frames=b.snapshot.get('projectileFrames',[])
        if frames:
            previous=self.shots
            for _,rows in frames:
                now={}
                for r in rows:
                    p=cell(b,r[2],r[3])
                    if p is not None:now[r[0]]=p
                if not now.keys()<=self.shots.keys():self.events.add('shot')
                previous,self.shots=self.shots,now
            self.motion={i:(p[0]-previous[i][0],p[1]-previous[i][1])
                         for i,p in self.shots.items() if i in previous}
        for _,rows in b.snapshot.get('beamFrames',[]):
            beams={cell(b,r[2],r[3]) for r in rows}
            beams.discard(None)
            if not beams.issubset(self.beams):self.events.add('beam')
            self.beams=beams

    def draw(self,x):
        for side,kind,(y,u),hp,air in self.units.values():
            k=14+side*4
            code=((kind*2654435761)%4093+1)/4094
            x[k,y,u]+=1 if side else code*hp
            x[k+1,y,u]+=hp if side else code*code
            x[k+2,y,u]+=code
            x[k+3,y,u]+=air
        for i,(y,u) in self.shots.items():
            x[22,y,u]+=1
            dy,dx=self.motion.get(i,(0,0))
            x[23,y,u]+=dx
            x[24,y,u]+=dy
        for y,u in self.beams|self.hit:x[25,y,u]=1
        x[26]=self.memory
        self.hit.clear()
        self.events.clear()

def advance(b,stop,stats):
    obs=b.observer
    obs.events.discard('spawn')  # Expected own drop at the start of a delay.
    while b.tick<stop and not b.done:
        wake=obs.events
        if wake:
            stats.update(wake)
            stats['interrupts']+=1
            break
        b.step(min(b.tick+POLL,stop),borrow=True)
        stats['polls']+=1


def wait_allowed(b,left):
    return bool(b.sent) and b.tick+RESERVE+left<b.end

def wait_until(b,left,w):
    return min(b.end-left-RESERVE,b.tick+max(1,w))
