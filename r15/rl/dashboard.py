"""python dashboard.py training/R10_multi_v1 training/R15_multi_v1"""
import json,sys
from pathlib import Path
def snapshot(states,active,episodes,origin,evolve,rate,duration):
    from datetime import datetime,timezone
    def stats(rows):
        n=len(rows)
        return dict(n=n,clears=sum(r['score'][0]==3 for r in rows),
            stars=round(sum(r['score'][0] for r in rows)/n,3) if n else None,
            damage=round(sum(r['score'][1] for r in rows)/n,2) if n else None,
            haste1=sum('1' in r['events']['haste'] for r in rows),
            sparky=sum(r['events']['sparky']!='0' for r in rows),
            freeze=sum(r['events']['freeze']!='0' for r in rows))
    from rl.objective import health, monitor, OBJECTIVE, comparison
    data={}
    window=[]
    total=[]
    for district in active:
        st=states[district]
        rows=[r for r in st.get('pairs',[]) if r['style']=='policy']
        total.extend(rows)
        window.extend(st.get('pairs',[]))
        data[district]=dict(custom=monitor(st.get('pairs',[])),policy=stats(rows),last64=stats(rows[-64:]),
            sources={k:stats([r for r in rows if r.get('source')==k]) for k in ('champion','mutation','human')},
            checks=st.get('checks',[])[-2:])
    return dict(utc=datetime.now(timezone.utc).isoformat(),episodes=episodes,r15Episodes=episodes-origin,
        evolve=evolve,nextBonus=rate if episodes-origin<duration else 0,
        health=health(states,active),objective=OBJECTIVE,matched=comparison(states,active,origin),custom=monitor(window),window='last 1024 pairs per district',policy=stats(total),districts=data)

def read(f):
    return json.loads(f.read_text(encoding='utf8'))

def generate(paths,destination):
    path=Path(paths[-1])
    m=read(path/'metrics.json')
    db={k:m[k] for k in ['episodes','start','r15Origin','evolve','special','seconds']}
    from rl.objective import comparison
    from rl.objective import health
    db['health']=health(m['results'],m['active'])
    db['matched']=comparison(m['results'],m['active'],m['r15Origin'])
    db['data']={}
    for district in m['active']:
        state=m['results'][district]
        db['data'][district]={k:state.get(k) for k in ['catalog','validation','panel','checks','lifetime','replays','diagnostics']}
        db['data'][district]['rows']=read(path/district/'pairs.json')
    dest=Path(destination)
    tmp=dest.with_suffix('.html.part')
    template=Path(__file__).with_name('dashboard15.html').read_text()
    tmp.write_text(template.replace('__DATA__',json.dumps(db,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')),encoding='utf8')
    tmp.replace(dest)

if __name__=='__main__':generate(sys.argv[1:],'dashboard.html')
