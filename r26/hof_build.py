"""Build a private R26 snapshot. Keep the input bundle and collection outside git."""
import hashlib,json,sys,zipfile
from pathlib import Path
from rl import panel26
from collection26 import stage,read

def replace(s,a,b):
    if s.count(a)!=1: raise ValueError(a)
    return s.replace(a,b)

def build(bundle,root,metrics,dest):
    if hashlib.sha256(bundle.read_bytes()).hexdigest()!='2805ac5c6521344b31c4b420edb6d49fb3347da86adcb7f909d14b35148ecb9f':
        raise ValueError('R26 archive mismatch')
    pools,skips=stage(root,read(metrics)['results'])
    if skips: raise ValueError(skips)
    data=json.dumps(pools,sort_keys=True,separators=(',',':'))
    print('Snapshot',hashlib.sha256(data.encode()).hexdigest())
    with zipfile.ZipFile(bundle) as z:
        files={k:z.read(k) for k in z.namelist()}
    files['runner.py']=files['runner.py'].decode().replace('R26.ipynb','R26_HOF.ipynb')
    key='trainer/rl/train.py'
    src=replace(files[key].decode(),'    def prepare(slug):\n        train,hold=loadboards(slug,hall)',"""    from rl import collection26
    snapshot=(root/'rl/hof.json').read_bytes()
    snapshot_id=hashlib.sha256(snapshot).hexdigest()
    pools=json.loads(snapshot)
    print('R26 · HOF',snapshot_id,flush=True)
    def prepare(slug):
        catalog,validation,docs=pools[slug]
        train={k:docs[k] for k in catalog}
        hold={k:docs[k] for k in validation}
        for k,b in docs.items():
            if ident(b)!=k or not valid(slug,b):raise ValueError('Bad snapshot '+slug)""")
    src=replace(src,"st['catalog']=raid.catalog(hall/slug,ident,train)","st['catalog']=catalog")
    src=replace(src,"st['validation']=raid.catalog(hall/slug/'validation',ident,hold)","st['validation']=validation")
    src=replace(src,"plan=raid22.schedule(slug,d['catalog'],turn,tasks)","plan=collection26.balanced(slug,d['catalog'],turn,tasks)")
    src=replace(src,"row.update(**info,version=26","row.update(**collection26.telemetry(info,snapshot_id),version=26")
    compile(src,key,'exec')
    files[key]=src
    files['trainer/rl/hof.json']=data
    files['trainer/rl/collection26.py']=Path(__file__).with_name('collection26.py').read_bytes()
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as out:
        for k,v in files.items():out.writestr(k,v)

if __name__=='__main__':build(*map(Path,sys.argv[1:]))
