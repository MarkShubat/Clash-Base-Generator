"""Short, separate supervised updates. No rewards, value targets or PPO ratios."""
from collections import Counter
import numpy as np
import torch
import torch.nn.functional as F
from rl import probe27, timing, perf, support27

# capital_spells.csv, Radius / 100 for 19.32.4
RADII = {"Lightning":1.5, "Jump":3.2, "Frost":4.2, "Rage":4.5, "Heal":4.5,
         "Endless Haste":6., "Graveyard":3.2}


def weight(offset, budget):
    # Reserve the last quarter of each experiment for pure PPO.
    cutoff = min(8192, budget * 3 // 4)
    return max(0., 1. - offset / max(1, cutoff))


def prepare(records, select, play, spells):
    result = []
    for record in records:
        if not record["eligible"]:
            continue
        script = probe27.Script(record, "E")
        _, rows, _, _ = probe27.rollout(script, select, play, spells)
        if script.flags or len(script.completed) != len(record["trace"]):
            raise ValueError(("incomplete demonstration", record["name"], script.flags))
        result.append((record["name"], rows))
    if not result:
        raise ValueError("No verified training demonstrations")
    return result


def targets(rows, n):
    """Each recruitment action can choose any legal remaining card of that kind."""
    remaining = Counter()
    labels = np.zeros((len(rows), n), dtype=np.float32)
    masks = []
    for i in reversed(range(len(rows))):
        _, f, mask, a, *_ = rows[i]
        if f[-1]:
            mask = rows[i][5]  # before applying the scripted choice
            remaining[int(a[0])] += 1
            for c, count in remaining.items():
                if mask[c]:
                    labels[i,c] = count
        else:
            remaining.clear()
            if not a[5]:
                labels[i,a[0]] = 1
        if not mask[n if a[5] else a[0]]:
            raise ValueError("Action outside the free mask")
        masks.append(mask)
    labels /= np.maximum(1,labels.sum(1,keepdims=True))
    return labels, np.stack(masks[::-1])


def soft_loss(logits, distance, valid):
    q = (-.5 * distance).masked_fill(~valid, -torch.inf).softmax(1)
    return -(q * logits.masked_fill(~valid,-1e8).log_softmax(1)).sum(1).mean()


def loss(net, rows, names, spell):
    # Replay GRU from scratch with current weights, through both waves.
    def tensor(v):
        return torch.as_tensor(v,device=spell.device)
    def stack(i):
        return tensor(np.stack([r[i] for r in rows]))
    labels, legal = targets(rows, net.n)
    f, a = stack(1), stack(3).long()
    # Encode duplicate previews only once. Preserve every recurrent step.
    unique = {}
    idx = tensor([unique.setdefault(id(row[0]),i) for i,row in enumerate(rows)])
    ids, inverse = torch.unique(idx, return_inverse=True)
    x = tensor(np.stack([rows[i][0] for i in ids.tolist()])).float()
    m,z = perf.encode(net,x)
    f,extra,support=support27.split(net,f)
    z = (net.inp(torch.cat([z[inverse],f[:,12:]],1))+net.rule(f[:,:3])+net.context(f[:,3:12])+extra).tanh()
    y = net.mem(z[None])[0][0]
    card,_,_,wait,_ = net.head(y).split([net.n,512,512,665,4],1)
    legal = tensor(legal)
    build = f[:,-1].bool()
    act = ~build
    drop = act & (a[:,5]==0)
    cp = card.masked_fill(~legal[:,:-1],-1e8).log_softmax(1)
    ce = -(cp*tensor(labels)).sum(1)
    gate = act & legal[:,-1]
    pause = F.binary_cross_entropy_with_logits(timing.pause_logits(net.pause(y)[gate,0],None if support is None else support[gate]),a[gate,5].float()) if gate.any() else y.sum()*0
    # A terminal deployment has no meaningful next interval.
    duration = act.clone()
    duration[:-1] &= act[1:] & (f[1:,-5] == f[:-1,-5])
    duration[-1] = False
    elapsed = y.sum()*0
    if duration.any():
        holds = a[duration,5]
        grid = tensor([[timing.duration(j,h) for j in range(665)] for h in (False,True)]).float()[holds]
        center = grid.gather(1,a[duration,4,None])
        distance = ((grid-center)/(2+.18*center)).square()
        elapsed = soft_loss(timing.duration_logits(wait[duration],holds,None if support is None else support[duration]),distance,torch.ones_like(grid,dtype=torch.bool))
    c = a[drop,0]
    loc = perf.selected_xy(net,m[inverse[drop]],y[drop],c)
    valid = x[inverse[drop],0].flatten(1).bool() | spell[c,None]
    if not valid.gather(1,a[drop,1,None]).all():
        raise ValueError("Illegal target cell")
    # Fractional subcell position affects the target, not a forced exact offset.
    pos = a[drop,1,None]
    xy = (a[drop,2:4]-256)/512.
    grid = torch.arange(2500,device=spell.device)[None]
    d2 = (grid%50-pos%50-xy[:,0:1]).square() + (grid//50-pos//50-xy[:,1:2]).square()
    sigma = tensor([max(.65,.35*RADII.get(name,0)) for name in names])[c,None]
    place = soft_loss(loc,d2/sigma.square(),valid)
    # Equal per-raid sampling. Weaker recruitment weight than execution.
    return .25*ce[build].mean() + ce[drop].mean() + place + .5*(pause+elapsed)


def update(net, bank, names, spells, offset, budget):
    scale = weight(offset,budget)
    if scale == 0:
        return dict(weight=0.)
    name, rows = bank[(offset//16) % len(bank)]
    net.zero_grad(set_to_none=True)
    value = loss(net, rows, names, spells)
    value.backward()
    grad = torch.nn.utils.clip_grad_norm_(net.parameters(), .6, error_if_nonfinite=True)
    # Standalone SGD leaves PPO Adam moments intact and has no momentum tail.
    with torch.no_grad():
        for p in net.parameters():
            if p.grad is not None:
                p.add_(p.grad,alpha=-.005*scale)
    net.zero_grad(set_to_none=True)
    return dict(name=name,weight=scale,loss=value.item(),grad=grad.item(),rows=len(rows))
