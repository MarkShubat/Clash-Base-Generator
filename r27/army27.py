"""Free composition probes conditioned on the observed human trajectory only."""
import torch
from rl import perf, seeds27


@torch.no_grad()
def sample(net, names, features, condition, hidden, phase, carried, spell, costs, mode, seed, count=512):
    device = features.device
    generator = torch.Generator(device=device).manual_seed(seed)
    miner,golem,haste,dragon,sparky,graveyard = map(names.index,(
        "Super Miner","Mountain Golem","Endless Haste","InfernoDragon","Mega Sparky","Graveyard"))
    n = len(names)
    counts = torch.zeros(count,n,device=device,dtype=torch.long)
    remaining = torch.tensor([250,7],device=device).repeat(count,1)
    ids = torch.arange(count,device=device)
    h = hidden.expand(1,count,-1).contiguous() if hidden is not None else None
    f = torch.zeros(count,n+17,device=device)
    f[:,:12] = torch.tensor(condition,device=device)
    f[:,:4] = torch.tensor([1,0,0,0] if mode=="open" else [0,0,1,0],device=device)
    f[:,-5] = phase
    f[:,-1] = 1
    costs = torch.as_tensor(costs,device=device)
    while (remaining>0).any():
        active = remaining.sum(1)>0
        kind = (remaining[:,0]==0).long()
        left = remaining[ids,kind]
        legal = (spell[None]==kind[:,None].bool()) & (costs[None]<=left[:,None])
        if mode=="cap3":
            legal[:,miner] &= counts[:,miner]<3
        need = (counts[:,golem]>0)&(counts[:,haste]==0)&kind.bool()
        if not carried:
            legal[need] &= costs[None] <= left[need,None]-costs[haste]
            legal[need,haste] = True
        legal[:,haste] &= (counts[:,haste]==0) & (not carried)
        if not legal[active].any(1).all():
            raise ValueError("Empty recruitment mask")
        legal[~active,0] = True
        f[:,12:-5] = counts/10
        f[:,-3] = remaining[:,0]/250
        f[:,-2] = remaining[:,1]/7
        a,_,h = perf.recruit(net,features.expand(count,-1),f,legal,h,generator=generator)
        c = a[:,0]
        counts[ids[active],c[active]] += 1
        remaining[ids[active],kind[active]] -= costs[c[active]]
        if (remaining<0).any():
            raise ValueError("Invalid budget")
    if not carried and ((counts[:,golem]>0)&(counts[:,haste]==0)).any():
        raise ValueError("Missing haste")
    if ((counts@costs)!=257).any():
        raise ValueError("Invalid army")
    selected = counts>0
    return dict(n=count,mode=mode,phase=phase+1,seed=seed,
                miners=int(selected[:,miner].sum()),minerTotal=int(counts[:,miner].sum()),
                graveyard=int(selected[:,graveyard].sum()),sparky=int(selected[:,sparky].sum()),
                golem=int(selected[:,golem].sum()),golemDragon=int((selected[:,golem]&selected[:,dragon]).sum()))
