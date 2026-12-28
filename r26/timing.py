"""Decision timing in native ticks. No unit orders, privileged targets or future events."""
from collections import Counter

POLL = 12
# Events are edge-triggered. A deliberate hold can skip routine changes.
URGENT = ('tesla', 'dragon', 'coreLoss', 'coreHit', 'screenLoss', 'wipe')
TACTICAL = ('zone', 'enemy', 'burst', 'blast', 'beam')
GAP = dict(zone=48, enemy=48, burst=48, blast=48, beam=80, screenLoss=32, coreHit=32)
CORE = {'Mega Sparky','Mountain Golem','Super PEKKA','InfernoDragon','Flying Fortress','Super Dragon'}


def wait_allowed(b,left):
    return not b.done and b.tick < b.end-int(left)


def wait_until(b,left,w):
    return min(b.end-int(left),b.tick+max(1,int(w)))


def observe(obs,b,old,new,added,lost,damaged,structures):
    """Accumulate spatial evidence until the next decision, including a final poll."""
    markers=obs.markers
    def key(row):
        return obs.registry.get(row[1],'').removeprefix('capital:')
    if structures-obs.structures:
        obs.events.add('tesla')
    # Recompute the mask only on destruction or a change in active jumps.
    jumps=getattr(b,'_jumps',())
    if structures!=obs.structures or jumps!=obs.jumps:
        if obs.zone is not None:
            zone=set(b.reachable())
            opened=zone-obs.zone
            if opened:
                obs.events.add('zone')
            obs.zone=zone
        obs.jumps=jumps
    for i in added:
        row=new[i]
        if row[0] and key(row)=='Defensive Super Dragon':
            obs.events.add('dragon')
    if not damaged:
        return
    if len(damaged)>=3:
        obs.events.add('burst')
    surviving=[]
    for i,row in new.items():
        if row[0] or key(row) not in CORE:
            continue
        surviving.append(row[2])
        if i in old:
            hp,prev=row[3],old[i][3]
            if prev-hp>=.15 or any(hp<=t<prev for t in (.75,.5,.25)):
                obs.events.add('coreHit')
                markers[0].add(row[2])
    if not any(not row[0] for row in new.values()):
        obs.events.add('wipe')
    for i in lost:
        side,_,pos,*_=old[i]
        if side:continue
        markers[1].add(pos)
        if key(old[i]) in CORE:
            obs.events.add('coreLoss')
            markers[0].add(pos)
        elif any(max(abs(y-pos[0]),abs(x-pos[1]))<=4 for y,x in surviving):
            obs.events.add('screenLoss')


def advance(b,stop,stats,hold=False):
    """Consume each edge once. Preserve observed cues even when polling continues."""
    obs=b.observer
    start=b.tick
    kind='hold' if hold else 'delay'
    reason=None
    while True:
        events=obs.events.copy()
        obs.events.clear()
        stats.update(events)
        for name in URGENT+(() if hold else TACTICAL):
            if name in events and b.tick-obs.last_wake.get(name,-10000)>=GAP.get(name,0):
                reason=name
                break
        if b.done or b.tick>=stop:
            reason=None
            break
        if reason:
            obs.last_wake[reason]=b.tick
            stats['interrupts']+=1
            stats['wake/'+kind+'/'+reason]+=1
            break
        if events:stats['filteredPolls']+=1
        b.step(min(b.tick+POLL,stop),borrow=True)
        stats['polls']+=1
    stats[kind+'Requests']+=1
    if b.tick==stop:stats[kind+'Completed']+=1
    if b.tick==start:stats[kind+'Immediate']+=1
    return reason


def wave_stats(sent,spells,stats,at_start):
    """Small per-wave event and drop summaries. Never store hidden board data."""
    groups=Counter()
    troops=[]
    spells_at=[]
    key=[]
    for tick,drop in sent:
        t=round(tick*.016,3)
        if drop.card in spells:
            spells_at.append([drop.card,t])
        else:
            troops.append(t)
            groups[str(int(t//30)*30)]+=1
            if drop.card in CORE:key.append([drop.card,t])
    counters={k:v for k,v in (stats-at_start).items()
              if k.startswith(('wake/','hold','delay')) or k in
              ('filteredPolls','requestedWaitTicks','waitTicks','requestedDelay','actualDelay','newZone','polls','interrupts')}
    return dict(first=troops[0] if troops else None,last=troops[-1] if troops else None,
                by30=dict(groups),spells=spells_at,core=key,remainingAt30=sum(t>=30 for t in troops),
                counters=counters)


def duration_logits(wait,pause):
    """Prior over 665 native tick bins. Preserve support and learned residuals."""
    import torch
    ticks=torch.arange(wait.shape[-1],device=wait.device,dtype=wait.dtype)
    # The inherited logits were trained with near-constant interruptions.
    # Re-centre spacing for successive drops, keep longer voluntary holds.
    prior=torch.where(pause[:,None].bool(),
                      1.25*torch.log1p(ticks/22),
                      1.65*torch.log1p(ticks/4))
    return wait-torch.log1p(ticks/10)-prior
