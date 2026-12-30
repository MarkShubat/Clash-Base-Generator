"""G1 pilot: generate private candidates on 16 old layouts. See docs/G1.md."""
import json
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage as nd
from scipy.spatial.distance import cdist

from check_b4 import measure, terrain
from check_b33 import geometry
from check_b34 import profile
from check_b36 import Board, MODELS, catalog


def metrics(card, cat, board):
    grid, walk, _ = terrain(card['district'])
    built = np.zeros_like(walk)
    free = walk.copy()
    for k,x,y,*_ in card['items']:
        if k=='Wall':
            free[y,x] = False
        elif not k.endswith('Trap') and k not in ('Mine','Mega Mine'):
            s = cat[0][k]
            built[y:y+s,x:x+s] = True
    region = nd.distance_transform_edt(~built)<=2
    out = []
    for mode,mask in enumerate([region & free & ~built,region]):
        xy = np.argwhere(mask)[:,::-1]+.5
        ds = cdist(xy,board.xy[:len(board.idx)])
        hits = (ds>=board.lo)&(ds<=board.hi)&board.modes[mode]
        count = hits.sum(1)
        loss = (hits & (count[:,None]==1)).sum(0).max()
        holes = np.zeros_like(mask)
        holes[mask] = count==0
        labels,_ = nd.label(holes)
        largest = np.bincount(labels.ravel(),minlength=2)[1:].max()
        out.append([holes.sum(),(count<2).sum(),holes.sum()+loss,largest,len(xy)])
    return np.array(out)


def score(card,cat,weights,batches=8):
    base,_ = measure(card,cat,batches)
    p,m,_,_,f,_ = profile(card['items'],terrain(card['district'])[0])
    g = geometry(card['items'])[3:]
    s = p.copy()
    for ix in ([0,3],[1,4,6],[2,5,7]):
        s[ix] /= max(1,s[ix].sum())
    near = p[[0,1,3,4]].sum()
    xs = [np.r_[base,p],np.r_[base,g,m,f],np.r_[base,g,near,s,f]]
    return np.array([x@weights[k] for k,x in zip(MODELS,xs)])


def utility(stats,ref):
    # Equal weight to ground and air. Ratios use original band sizes.
    return ((ref[:,:4]-stats[:,:4])/[1,2,1,2]/ref[:,4:]).sum()


def movable(k):
    return k in ('Small Hut','Thatched Hut','Army Camp','Spell Storage') or k.endswith(('House','Cabin','Factory','Barracks'))


def mixed(card,cat,weights,ref,rng):
    # Greedy feasible changes of role, scored with a common zero dT
    # for screening only. Final selection always uses a fresh full score.
    current = card
    history = []
    first = score(card,cat,weights,0)
    for _ in range(6):
        board = Board(current,cat)
        items = current['items']
        other = [i for i,row in enumerate(items) if movable(row[0])]
        swaps = [(int(i),j) for i,s in zip(board.idx,board.size) for j in other if cat[0][items[j][0]]==s]
        rng.shuffle(swaps)
        checks = []
        for i,j in swaps[:42]:
            new = [r.copy() for r in items]
            new[i][1:3],new[j][1:3] = new[j][1:3],new[i][1:3]
            cand = dict(card,items=new)
            stats = metrics(cand,cat,Board(cand,cat))
            if (stats>ref).any():
                continue
            gains = score(cand,cat,weights,0)-first
            checks.append((gains.mean()+.4*gains.min()+utility(stats,ref),cand))
            if len(checks)>=7:
                break
        if not checks:
            break
        best = max(checks,key=lambda p:p[0])
        history.append(best)
        current = best[1]
    return max(history,key=lambda p:p[0])[1] if history else card


def tune(card,cat,weights,ref,rng,policy=None):
    b = Board(card,cat)
    from check_b36 import coverage
    if policy is not None:
        policy.setup(b)
    masks = [coverage(b,m) for m in (0,1)]
    def fast(row):
        bonus = 0.
        for m,ms in enumerate(masks):
            bits = twice = 0
            hits = []
            for k,v in ms.items():
                mask = v[row[k]]
                twice |= bits & mask
                bits |= mask
                hits.append(mask)
            holes = b.counts[m]-bits.bit_count()
            thin = b.counts[m]-twice.bit_count()
            if holes>ref[m,0] or thin>ref[m,1]:
                return None
            single = bits ^ twice
            worst = holes+max((single & h).bit_count() for h in hits)
            if worst>ref[m,2]:
                return None
            bonus += (ref[m,0]-holes+.5*(ref[m,1]-thin)+ref[m,2]-worst)/b.counts[m]
        return bonus
    coef = np.array([weights[k][3:5]+weights[k][6:8]+([0.]*3 if k=='pairs' else weights[k][9:12]) for k in MODELS])
    start = b.evaluate(b.orig[None])[0]
    best = b.orig.copy()
    value = fast(best)
    for _ in range(40):
        u = np.tile(best,(64,1))
        for n in (64,32,16):
            i,j = b.swaps[rng.integers(len(b.swaps),size=n)].T
            a = np.arange(n)
            u[a,i],u[a,j] = u[a,j],u[a,i]
        gains = (b.evaluate(u)-start)@coef.T
        choices = []
        extra = policy.bonuses(u) if hasattr(policy,"bonuses") else np.zeros(len(u))
        for row,gain,adjust in zip(u,gains,extra):
            bonus = fast(row)
            if bonus is not None:
                v = gain.mean()+.4*gain.min()+bonus+adjust
                if v>value+1e-8:
                    choices.append((v,row))
        for v,row in sorted(choices,key=lambda p:-p[0]):
            if policy is not None and not policy.accept(row):
                continue
            cand = b.materialize(row)
            if (metrics(cand,cat,Board(cand,cat))<=ref).all():
                best,value = row.copy(),v
                break
    return b.materialize(best)


def generate(args):
    ident,name,card,cat,weights = args
    ref = metrics(card,cat,Board(card,cat))
    before = score(card,cat,weights)
    routes = []
    for j in range(3):
        rng = np.random.default_rng([int(ident[:8],16),101,j])
        seed = mixed(card,cat,weights,ref,rng) if j else card
        cand = tune(seed,cat,weights,ref,rng)
        stats = metrics(cand,cat,Board(cand,cat))
        gain = score(cand,cat,weights)-before
        assert (stats<=ref).all() and (stats[:,4]==ref[:,4]).all()
        routes.append((gain.mean()+.4*gain.min()+utility(stats,ref),j,cand,stats,gain))
    _,j,cand,stats,gain = max(routes,key=lambda r:r[0])
    assert gain.min()>0
    src,dst = card['items'],cand['items']
    assert Counter((cat[0][k],x,y) for k,x,y,*_ in src)==Counter((cat[0][k],x,y) for k,x,y,*_ in dst)
    assert [r[:1]+r[3:] for r in src]==[r[:1]+r[3:] for r in dst]
    fixed = set(range(len(src)))-set(Board(card,cat).idx)-{i for i,r in enumerate(src) if movable(r[0])}
    assert all(src[i]==dst[i] for i in fixed)
    changes = sum(a!=b for a,b in zip(src,dst) if movable(a[0]))
    orig_kind = {(x,y):k for k,x,y,*_ in src}
    changed = sum(orig_kind[x,y]!=k for k,x,y,*_ in dst)
    return dict(name=name,id=ident,candidate=cand,baseline=ref.tolist(),after=stats.tolist(),
                gain=gain.tolist(),route=j,changed=changed,moved_support=changes)


def main(deck,table,freeze,out):
    cat = catalog(table)
    cards = {k[:12]:v for k,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    weights = json.loads(next(l[7:] for l in Path(freeze).read_text().splitlines() if l.startswith('frozen ')))
    df = pd.read_csv('docs/G0-A6.csv')
    tasks = [(r.id,r['name'],cards[r.id],cat,weights) for _,r in df.iterrows()
             if r.split=='train' and r['name'].endswith(('_tournament_01','_internet_01'))]
    assert len(tasks)==16
    with open(out,'x') as fh, Pool(4) as pool:
        for result in pool.imap(generate,tasks):
            print(json.dumps(result),file=fh,flush=True)
            print(result['name'],result['changed'],result['moved_support'],np.round(result['gain'],2),flush=True)


if __name__=='__main__':
    main(*sys.argv[1:])
