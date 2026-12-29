"""R27.6. Observable reserve, pace and core state. No compulsory waits."""
import torch

SIZE = 8
KEYS = {"Mountain Golem","Mega Sparky"}


def features(b, costs, spells):
    first = next((t for t,d in b.sent if d.card in KEYS),None)
    troop = sum(int(n)*costs[c] for c,n in b.inventory.items() if c not in spells)
    magic = sum(int(n)*costs[c] for c,n in b.inventory.items() if c in spells)
    recent = sum(costs[d.card] for t,d in reversed(b.sent)
                 if b.tick-t<=625 and d.card not in spells)
    obs = b.observer
    hp = max((v[3] for v in obs.units.values() if v[0]==0 and
              obs.registry.get(v[1],'').removeprefix('capital:') in KEYS),default=0.)
    return [troop/250,magic/7,recent/250,min(1,(b.tick-b.sent[-1][0])/625) if b.sent else 0,
            float(first is not None),min(1,(b.tick-first)/3750) if first is not None else 0,
            hp,float(any(n and c in KEYS for c,n in b.inventory.items()))]


def split(net,f):
    if f.shape[1]!=net.n+17+SIZE:
        return f,0,None
    s=f[:,:SIZE]
    return f[:,SIZE:],net.support(s),s


def exploration(s):
    # Keep the opening close to R26. Allow long delays once support is available.
    if s is None:
        return None
    return (.06+.52*s[:,4]*s[:,6].clamp(0,1)+.13*s[:,2].clamp(0,1)).unsqueeze(1)
