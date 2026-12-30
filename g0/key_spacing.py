"""Explore key defence spacing. See docs/Spacing.md."""
import sys
from collections import Counter
import numpy as np
from check_b4 import load_archive, catalog, signature, json, Path
from check_b33 import human, load

KEY = ['Inferno Tower','Blast Bow','Rocket Artillery','Mini-Minion Hive','Super Dragon Post']


def sample(deck,journal,table,hof):
    df,a,b,y,_=load(deck,journal)
    source={i[:12]:signature(c) for i,c in json.loads(Path(deck).read_bytes())['cards'].items()}
    live=load_archive(hof)
    known={source[k]:j for j,k in enumerate(df.id)}
    valid=np.isin(np.arange(len(df)),[known.get(signature(c),-1) for c in live.values()])
    ranks={}
    for d in df.district.unique():
        idx=np.flatnonzero(valid & (df.district.values==d))
        r=human(idx,a,b,y,np.isin(a,idx)&np.isin(b,idx))
        ranks.update(zip(idx,r))
    widths=catalog(table)[0]
    for name,c in live.items():
        rank=ranks.get(known.get(signature(c)),99)
        items=[(k,x+widths[k]/2,y+widths[k]/2,widths[k]) for k,x,y,*_ in c['items'] if widths[k] in (3,4)]
        items.sort(key=lambda z: KEY.index(z[0]) if z[0] in KEY else 5)
        n=sum(k in KEY[:4] for k,*_ in items)
        m=sum(k in KEY for k,*_ in items)
        yield name,c['district'],rank,items,n,m


def run(*args):
    rng=np.random.default_rng(112)
    records=[]
    for name,d,r,items,n,m in sample(*args):
        xy=np.array([v[1:3] for v in items])
        size=np.array([v[3] for v in items])
        pos=np.tile(np.arange(len(items)),(1001,1))
        for s in (3,4):
            ix=np.where(size==s)[0]
            pos[1:,ix]=rng.permuted(pos[1:,ix],axis=1)
        i,j=np.triu_indices(m,1)
        delta=np.abs(xy[pos[:,i]]-xy[pos[:,j]])
        dist=np.linalg.norm(delta,axis=2)
        for label,mask in [('core',j<n),('post',(i<n)&(j>=n)),('both',i>=n)]:
            if not mask.any():
                continue
            z=dist[:,mask]
            records.append(dict(name=name,d=d,r=r,label=label,z=z,delta=delta[0,mask],n=n,
                                pairs=[''.join(sorted([items[u][0][0],items[v][0][0]])) for u,v in zip(i[mask],j[mask])]))
    return records


if __name__=='__main__':
    data=run(*sys.argv[1:])
    for label in ['core','post','both']:
        for lo,hi in [(1,3),(1,5),(6,98),(99,99),(1,99)]:
            rows=[v for v in data if v['label']==label and lo<=v['r']<=hi]
            z=np.hstack([v['z'] for v in rows])
            mn=np.column_stack([v['z'].min(1) for v in rows])
            print(label,lo,hi,len(rows),z.shape[1],(z[0]<=10).sum(),(mn[0]<=10).sum(),np.round(np.percentile(mn[0],[25,50,75]),2))
            if lo==1 and hi==5:
                print(Counter(np.round(z[0],2).tolist()).most_common(12))
                for a in [z,mn]:
                    print('bins <=10 then (10,11] etc',np.histogram(a[0],bins=np.nextafter([0,*range(10,23),100],np.inf))[0])
                    print('shuffle',np.round(np.histogram(a[1:],bins=np.nextafter([0,*range(10,23),100],np.inf))[0]/1000,1))
    def summary(rows):
        z=np.hstack([v['z'] for v in rows])
        band=(z>10)&(z<=11)
        counts=band.sum(1)
        delta=np.vstack([v['delta'] for v in rows])
        p=np.concatenate([v['pairs'] for v in rows])
        print('N, <10, =10, 10–11, 11–12, bases, expected, 95%, max',len(p),int((z[0]<10).sum()),int((z[0]==10).sum()),int(counts[0]),int(((z[0]>11)&(z[0]<=12)).sum()),sum(bool(((v['z'][0]>10)&(v['z'][0]<=11)).any()) for v in rows),counts[1:].mean(),np.percentile(counts[1:],[2.5,97.5]),counts[1:].max())
        print(Counter(p[band[0]].tolist()),Counter(map(tuple,np.sort(delta[band[0]],1).tolist())).most_common(5))
    core=[v for v in data if v['label']=='core']
    for lo,hi in [(1,3),(1,5),(6,98),(99,99),(1,99)]:
        summary([v for v in core if lo<=v['r']<=hi])
    for d in sorted(set(v['d'] for v in core)):
        print(d)
        for lo,hi in [(1,5),(6,98)]:
            summary([v for v in core if v['d']==d and lo<=v['r']<=hi])
    rng=np.random.default_rng(51)
    contrast=[]
    for d in sorted(set(v['d'] for v in core)):
        vals=[]
        for v in core:
            if v['d']==d and v['r']<99:
                z=v['z'][0]
                vals.append((v['r'],np.mean((z>10)&(z<=11))))
        rates=np.array(sorted(vals))[:,1]
        draws=np.vstack([rates,rng.permuted(np.tile(rates,(10000,1)),axis=1)])
        contrast.append(draws[:,:5].mean(1)-draws[:,5:].mean(1))
    effect=np.mean(contrast,0)
    print('equal districts',effect[0], np.percentile(effect[1:],[2.5,97.5]),sum(effect[1:]>=effect[0]))
    for label in ['core','post','both']:
        rows=[v for v in data if v['label']==label and v['r']<=5]
        z=np.hstack([v['z'][0] for v in rows])
        print(label,np.histogram(z,bins=np.nextafter([0,*range(6,16),100],np.inf))[0])
        delta=np.vstack([v['delta'] for v in rows])
        print('boundary',np.sort(delta[z==10],axis=1).tolist())
        print('under 10',Counter(np.concatenate([v['pairs'] for v in rows])[z<10].tolist()))
    for lo,hi in [(1,3),(1,5),(6,98),(99,99)]:
        near=[]
        for v in core:
            if lo<=v['r']<=hi:
                n=v['n']
                mat=np.full((n,n),np.inf)
                mat[np.triu_indices(n,1)]=v['z'][0]
                near.extend(np.minimum(mat,mat.T).min(1))
        q=np.array(near)
        print('nearest',lo,hi,len(q),np.median(q),np.histogram(q,bins=np.nextafter([0,9,10,11,12,13,100],np.inf))[0])
    for v in data:
        if v['label']=='both':
            z=v['z'][0]
            print('dragon',v['r'],int(((z>12)&(z<=13)).sum()))
    for lo,hi in [(1,3),(1,5),(6,98),(99,99)]:
        z=np.hstack([v['z'][0] for v in core if lo<=v['r']<=hi])
        print('fine',lo,hi,np.histogram(z,[0,9,9.5,10,10.0001,10.5,11.0001,100])[0])
