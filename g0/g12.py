"""Matched G1.2 generation. See docs/G12-run.md."""
import json
import sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from check_b4 import load_archive, signature, terrain
from check_b36 import Board, catalog
from g11 import Protect
from pilot_g1 import tune, metrics, score, movable
from verify_g1 import unseen
from key_spacing import KEY

CORE = set(KEY[:4])


def baseline(job):
    name,ident,card,cat,weights = job
    ref = metrics(card,cat,Board(card,cat))
    rng = np.random.default_rng([int(ident[:8],16),110])
    flex = tune(card,cat,weights,ref,rng,Protect('flex',card,cat))
    return dict(name=name,id=ident,card=card,flex=flex)


def main(deck,table,freeze,hof,out):
    weights = json.loads(next(l[7:] for l in Path(freeze).read_text().splitlines() if l.startswith('frozen ')))
    cat = catalog(table)
    active = load_archive(hof)
    cards = {k[:12]:v for k,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    jobs = [(r['name'],r.id,cards[r.id],cat,weights) for _,r in pd.read_csv('docs/G0-A6.csv').iterrows()
            if r.split=='train' and signature(cards[r.id])==signature(active[r['name']])]
    assert len(jobs)==101
    with Pool(6) as pool, open(out,'x') as f:
        for row in pool.imap(baseline,jobs):
            print(json.dumps(row),file=f,flush=True)


def points(items,cat):
    return np.array([[x+cat[0][k]/2,y+cat[0][k]/2] for k,x,y,*_ in items])


class Guided(Protect):
    def setup(self,b):
        super().setup(b)
        self.core = np.where(np.isin(b.key,list(CORE)))[0]
        assert len(self.core)==sum(t[0] in CORE for t in b.card['items'])
        self.groups.extend([np.where(b.key=='Mini-Minion Hive')[0]] if 'Mini-Minion Hive' in b.key else [])
        self.coords = b.xy[b.orig]
        self.distances = cdist(self.coords,self.coords)
        np.fill_diagonal(self.distances,np.inf)
        self.reference = self.values(b.orig[None])[0]

    def values(self,u):
        ids = u[:,self.core]
        return credit(self.distances[ids[:,:,None],ids[:,None,:]].min(2)).mean(1)

    def bonuses(self,u):
        return .10*(self.values(u)-self.reference)


def credit(nearest):
    return np.where(nearest>10,np.clip((13-nearest)/2,0,1),
                    -np.clip(.5+(10-nearest)/3,0,1.5))


def spacing(p):
    d = cdist(p,p)
    np.fill_diagonal(d,np.inf)
    nearest = d.min(1)
    return float(credit(nearest).mean())


class FixedCore(Protect):
    def setup(self,b):
        super().setup(b)
        core = np.where(np.isin(b.key,list(CORE)))[0]
        b.swaps = b.swaps[~np.isin(b.swaps,core).any(1)]


def optimize(card,flex,cat,w):
    items = flex['items']
    ids = [i for i,t in enumerate(items) if t[0] in CORE]
    pos = points(items,cat)
    init = points(card['items'],cat)
    ref = metrics(card,cat,Board(card,cat))
    protect = Protect('flex',card,cat)
    protect.setup(Board(card,cat))
    if 'Mini-Minion Hive' in protect.b.key:
        protect.groups.append(np.where(protect.b.key=='Mini-Minion Hive')[0])
    # All key positions, including the Hive, checked against original deployment.
    depth = cdist(init[ids],protect.points).min(1)
    start = score(card,cat,w)
    base = score(flex,cat,w)
    best = flex
    bestvalue = .10*spacing(pos[ids])
    choices = []
    for ix,i in enumerate(ids):
        for j,(k,*_) in enumerate(items):
            if not (movable(k) or k in ('Giant Cannon','Large House2')):
                continue
            if cat[0][k]!=cat[0][items[i][0]]:
                continue
            p = pos[ids].copy()
            p[ix] = pos[j]
            value = .10*spacing(p)
            if value<=bestvalue or np.linalg.norm(pos[i]-pos[j])>12:
                continue
            if cdist(p[ix:ix+1],protect.points).min()<depth[ix]-2:
                continue
            choices.append((value,i,j))
    for value,i,j in sorted(choices,reverse=True):
        changed = [r.copy() for r in items]
        changed[i][1:3],changed[j][1:3] = changed[j][1:3],changed[i][1:3]
        cand = dict(flex,items=changed)
        board = Board(cand,cat)
        if (metrics(cand,cat,board)>ref).any():
            continue
        # Re-evaluate all depth exceptions including changes in mutual support.
        xy = board.xy[board.orig]
        d = cdist(xy,xy)
        support = ((d>=board.lo[:,None])&(d<=board.hi[:,None])&(d>0)&board.modes[0,:,None]).sum(0)
        dep = cdist(xy,protect.points).min(1)
        central = np.linalg.norm(xy-xy.mean(0),axis=1)
        if any(dep[v]<protect.depth[u]-2 and
               (central[v]>np.median(central) or dep[v]<np.median(dep) or
                support[v]<max(protect.initial[u],protect.usual))
               for g in protect.groups for u,v in zip(g[protect.depth[g].argsort()],g[dep[g].argsort()])):
            continue
        gain = score(cand,cat,w)-base
        if gain.mean()<-.035 or gain.min()<-.10 or (base+gain<np.minimum(start,base)-1e-9).any():
            continue
        val = value+min(0,gain.mean())+.25*min(0,gain.min())
        if val>bestvalue:
            bestvalue,best = val,cand
    return best


def traps(card,cand,cat):
    # Transfer local context within a small radius, lock directional logs.
    src = card['items']
    rows = [r.copy() for r in cand['items']]
    b = Board(card,cat)
    guns = np.array(sorted(set(b.idx)|{i for i,r in enumerate(src) if r[0] in CORE}))
    types = np.array([src[i][0] for i in guns])
    old,new = points(src,cat),points(rows,cat)
    group = np.array([(types==k)*(2 if k in CORE else 1) for k in np.unique(types)]).T
    walls = old[[i for i,r in enumerate(src) if r[0]=='Wall']]
    zone = Protect('flex',card,cat).points
    free = terrain(card['district'])[0]=='grass'
    for k,x,y,*_ in rows:
        s = cat[0][k]
        free[y:y+s,x:x+s] = False
    def context(p,xy):
        dist = cdist(p,xy[guns])
        return np.exp(-.5*(dist/4)**2)@group
    eligible = [i for i,r in enumerate(rows) if r[0] in ('Mine','Mega Mine','Zap Trap','Spear Trap')]
    target = context(old[eligible],old)
    losses = ((context(old[eligible],new)-target)**2).sum(1)
    moved = []
    for ix in np.argsort(-losses):
        if losses[ix]<.10:
            break
        i = eligible[ix]
        k,x,y,*_ = rows[i]
        s = cat[0][k]
        free[y:y+s,x:x+s] = True
        slots = [(u,v) for u in range(max(0,x-3),min(51-s,x+4))
                 for v in range(max(0,y-3),min(51-s,y+4))
                 if (u-x)**2+(v-y)**2<=9 and free[v:v+s,u:u+s].all()]
        p = np.array(slots)+s/2
        loss = ((context(p,new)-target[ix])**2).sum(1)+.045*((p-old[i])**2).sum(1)
        for fixed,weight in ((walls,.15),(zone,.06)):
            if len(fixed):
                ds = cdist(p,fixed).min(1)
                loss += weight*(ds-ds[slots.index((x,y))])**2
        j = loss.argmin()
        if loss[j]<losses[ix]*.80:
            x,y = slots[j]
            rows[i][1:3] = [x,y]
            moved.append(i)
        free[y:y+s,x:x+s] = False
    after = ((context(points(rows,cat)[eligible],new)-target)**2).sum()
    assert after<=losses.sum()+1e-7
    return dict(cand,items=rows),len(moved),[float(losses.sum()),float(after)]


def finish(job):
    r,cat,w = job
    card,flex = r['card'],r['flex']
    def objective(c):
        p = points([t for t in c['items'] if t[0] in CORE],cat)
        gain = score(c,cat,w)-original
        return gain.mean()+.4*gain.min()+.10*spacing(p)
    original = score(card,cat,w)
    policy = Guided('flex',card,cat)
    ref = metrics(card,cat,Board(card,cat))
    rng = np.random.default_rng([int(r['id'][:8],16),110])
    guided = tune(card,cat,w,ref,rng,policy)
    options = [guided]
    hive = np.where(policy.b.key=='Mini-Minion Hive')[0]
    if len(hive):
        lookup = {tuple(x):i for i,x in enumerate(policy.coords)}
        u = np.array([lookup[tuple(x)] for x in points(flex['items'],cat)[policy.b.idx]])
        if policy.accept(u):
            options.append(flex)
    else:
        options.append(flex)
    if any(spacing(points([t for t in c['items'] if t[0] in CORE],cat)) <
           spacing(points([t for t in card['items'] if t[0] in CORE],cat)) for c in options):
        rng = np.random.default_rng([int(r['id'][:8],16),110])
        lock = Protect('lock',card,cat)
        locked = tune(card,cat,w,ref,rng,lock)
        if not len(hive) or policy.accept(np.array([lookup[tuple(x)] for x in points(locked['items'],cat)[policy.b.idx]])):
            options.append(locked)
    def close(c):
        p = points([t for t in c['items'] if t[0] in CORE],cat)
        return int((cdist(p,p)<=10).sum()-len(p))//2
    selected = max(options,key=objective)
    if close(selected)>close(card):
        rng = np.random.default_rng([int(r['id'][:8],16),110])
        stable = tune(card,cat,w,ref,rng,FixedCore('flex',card,cat))
        if objective(stable)>=objective(selected)-.15:
            selected = stable
    spaced = optimize(card,selected,cat,w)
    final,n,loss = traps(card,spaced,cat)
    r['attempts'] = n
    if n and (score(final,cat,w)-score(spaced,cat,w)).min()<-.04:
        final,n,loss = spaced,0,[loss[0]]*2
    assert len(card['items'])==len(final['items'])
    for a,b in zip(card['items'],final['items']):
        assert a[0]==b[0] and a[3:]==b[3:]
        if a[0] in ('Wall','District Hall','Super Dragon Post','Log Trap'):
            assert a==b
    r.update(selected=selected,spaced=spaced,final=final,moved=n,loss=loss)
    r['stats'] = []
    for c in (card,flex,spaced,final):
        xy = points([t for t in c['items'] if t[0] in CORE],cat)
        distances = cdist(xy,xy)[np.triu_indices(len(xy),1)]
        r['stats'].append(dict(score=score(c,cat,w).tolist(),dist=distances.tolist(),
                               unseen=unseen(c,cat).tolist(),metrics=metrics(c,cat,Board(c,cat)).tolist()))
    assert (np.array(r['stats'][-1]['metrics'])<=r['stats'][0]['metrics']).all()
    return r


def build(src,table,freeze,out):
    cat = catalog(table)
    w = json.loads(next(l[7:] for l in Path(freeze).read_text().splitlines() if l.startswith('frozen ')))
    jobs = [(r,cat,w) for r in map(json.loads,open(src))]
    with Pool(6) as pool,open(out,'x') as f:
        for row in pool.imap(finish,jobs):
            print(json.dumps(row),file=f,flush=True)


def export(src,hof,out):
    import csv
    import io
    import zipfile
    from export_g1 import from_board
    stream = io.StringIO()
    writer = csv.writer(stream,delimiter=';')
    writer.writerow(['base','traps_moved']+[f'{stage}_{metric}' for stage in ('original','flex','final')
                     for metric in ('min_distance','under10','exact10','over10_to11','mean_score')])
    with zipfile.ZipFile(hof) as archive,zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as dest:
        for row in map(json.loads,Path(src).read_text().splitlines()):
            name = row['name']
            path, = [p for p in archive.namelist() if p.endswith('/'+name+'.json') and '/archive/' not in p]
            doc = json.loads(archive.read(path))
            doc.pop('collection',None)
            board = doc['board']
            original = row['card']
            assert signature(dict(items=from_board(board)))==signature(original)
            by_pos = {(item['x'],item['y']):item for item in board['items']}
            for stage in ('card','final'):
                for a,b in zip(original['items'],row[stage]['items']):
                    obj = by_pos[tuple(a[1:3])]
                    obj['x'],obj['y'] = b[1:3]
                assert signature(dict(items=from_board(board)))==signature(row[stage])
                prefix = 'original' if stage=='card' else 'G12'
                dest.writestr(f"{original['district']}/{prefix}_{name}.json",json.dumps(doc,separators=(',',':')))
            data = [name,row['moved']]
            for idx in (0,1,3):
                stat = row['stats'][idx]
                d = np.array(stat['dist'])
                data.extend([round(d.min(),3),sum(d<10),sum(d==10),sum((d>10)&(d<=11)),round(np.mean(stat['score']),4)])
            writer.writerow(data)
        dest.writestr('summary.csv',stream.getvalue().encode('utf-8-sig'))


if __name__=='__main__':
    {'baseline':main,'build':build,'export':export}[sys.argv[1]](*sys.argv[2:])
