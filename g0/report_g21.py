"""Summarise G2.1 and export private frame and component library."""
import sys
import json
import zipfile
from collections import Counter
from pathlib import Path
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from scipy.spatial.distance import cdist
from check_b33 import load,human
from g21 import load_archive,signature,catalog,terrain,CORE,points,trap


def pack(hof,deck,table,journal,results,freeze,out):
    from pilot_g1 import score, MODELS
    weights=json.loads(next(l[7:] for l in Path(freeze).read_text().splitlines() if l.startswith('frozen ')))
    for k in MODELS:
        weights[k][8]=0
        if k!='pairs':
            weights[k][-5:]=[0.]*5
    live=load_archive(hof)
    cat=catalog(table)
    df,a,b,y,_=load(deck,journal)
    ids={k:j for j,k in enumerate(df.id)}
    old={signature(c):ids[i[:12]] for i,c in json.loads(Path(deck).read_bytes())['cards'].items()}
    names={old[signature(c)]:n for n,c in live.items() if signature(c) in old}
    valid=np.isin(np.arange(len(df)),list(names))
    keep=valid[a]&valid[b]
    w,l=np.where(y>0,a,b),np.where(y>0,b,a)
    ranks={}
    for d in sorted(set(df.district)):
        ix=np.where(valid&(df.district.values==d))[0]
        ranks.update(zip(ix,human(ix,a,b,y,keep&np.isin(a,ix))))
    rows=list(map(json.loads,Path(results).read_text().splitlines()))
    assert len(rows)==654 and not any(r.get('failed') for r in rows)
    matrix={n:sorted([r for r in rows if r['name']==n],key=lambda r:r['seed']) for n in names.values()}
    records=[]
    components=[]
    with zipfile.ZipFile(hof) as source,zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as z:
        def write(path,obj):
            z.writestr(path,json.dumps(obj,ensure_ascii=False,separators=(',',':')))
        for d in set(df.district):
            z.write('district_topologies/'+d+'_topology.json','terrain/'+d+'.json')
        for idx,n in names.items():
            c=live[n]
            d=c['district']
            raw=c['items']
            walls=[i for i in raw if i[0]=='Wall']
            items=sorted([i for i in raw if i[0]!='Wall'],key=str)
            inv=Counter((k,lvl,m) for k,x,y,lvl,m in items)
            write('frames/'+n+'.json',dict(district=d,walls=walls,inventory=[[*k,v] for k,v in inv.items()]))
            prefix=[i for i in source.namelist() if i.endswith('/'+n+'.json') and '/archive/' not in i]
            assert len(prefix)==1
            doc=json.loads(source.read(prefix[0]))
            doc.pop('collection',None)
            write('original/'+n+'.json',doc)
            xy=points(items,cat)
            anchors=[i for i,r in enumerate(items) if r[0] in CORE]
            dist=cdist(xy,xy[anchors])
            for j,i in enumerate(anchors):
                k,x,y0,*_=items[i]
                group=np.where((dist.argmin(1)==j)&(dist[:,j]<=8))[0]
                parts=[[key,u-x,v-y0,lv,m] for key,u,v,lv,m in (items[g] for g in group)]
                assert [k,0,0,*items[i][3:]] in parts
                key=n+'_'+str(j+1)
                write('components/'+key+'.json',dict(source=n,district=d,anchor=k,origin=[x,y0],relative=parts))
                components.append([key,n,d,k,len(parts)])
            series=matrix[n]
            assert [r['seed'] for r in series]==list(range(6))
            assert len(set(signature(r['candidate']) for r in series))==6
            for r in series:
                candidate=r['candidate']['items']
                free=terrain(d)[0]=='grass'
                for k,x,v,*_ in candidate:
                    s=cat[0][k]
                    assert 0<=x<=50-s and 0<=v<=50-s and free[v:v+s,x:x+s].all()
                    free[v:v+s,x:x+s]=False
                doc['board']['items']=[dict(key=k,x=x,y=v,level=lv,**({'mode':m} if m else {})) for k,x,v,lv,m in candidate]
                write('runs/'+n+'/'+str(r['seed'])+'.json',doc)
                records.append([n,d,ranks[idx],r['seed'],*r['initial'],*r['final'],score(r['candidate'],cat,weights,0).mean()])
        cols=['score','ground','air','pairs']
        data=pd.DataFrame(records,columns=['name','district','rank','seed']+['before_'+k for k in cols]+cols+["reduced"])
        z.writestr('results.csv',data.to_csv(index=False))
        z.writestr('components.csv',pd.DataFrame(components,columns=['id','source','district','anchor','count']).to_csv(index=False))
        z.writestr('README.txt',Path('docs/G21.md').read_bytes())
    print('components',len(components))
    print(data.iloc[:,4:].mean())
    for key in ('score','reduced','ground','air','pairs'):
        tab=data.pivot(index='name',columns='seed',values=key)
        avg=tab.mean(1)
        best=tab.max(1) if key in ('score','reduced') else tab.min(1)
        acc=[]
        for v in (avg,best):
            q=np.array([v.get(names.get(i),np.nan) for i in range(len(df))])
            if key not in ('score','reduced'):
                q=-q
            diff=q[w]-q[l]
            acc.append([(int(sum(diff[m]>0)),int(sum(diff[m]==0))) for m in (keep&(y!=0),keep&(abs(y)==2))])
        print(key,acc)
        rho=[]
        for d in sorted(set(df.district)):
            block=tab.loc[data.loc[data.district==d,'name'].unique()]
            rho.append(spearmanr(block.iloc[:,:3].mean(1),block.iloc[:,3:].mean(1)).statistic)
        print('split',np.round(rho,2),np.nanmean(rho))
    data['group']=np.where(data['rank']<=5,'top','rest')
    print(data.groupby('group')[cols].mean())
    print(data[data.name=='skeleton_park_internet_05'][cols].mean())


if __name__=='__main__':
    pack(*sys.argv[1:])
