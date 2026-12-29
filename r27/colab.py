"""Build the private R27.6 Colab release from R26 HOF and the approved replay snapshot."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile
import build

DEMOS='6dd2a37a121b42c733217398ae78ad8ff45fd9c061bec56bc7a72330ed669cd8'


def runner(source):
    def change(a,b,count=1):
        nonlocal source
        if source.count(a)!=count:
            raise ValueError(a)
        source=source.replace(a,b)
    change("R18_multi_v1","R27_support",2)
    change("R26_HOF.ipynb","R27_6.ipynb",2)
    change("R26_multi_v1","R27_6_multi_v1")
    change("self.source='R25_multi_v1'","self.source='R26_multi_v1'")
    change("if (self.source==TARGET22)!=('r26Origin' in ck) or not ck.get('best25'):", """if (self.source==TARGET22)!=('trial27' in ck) or not ck.get('best25') or 'r26Origin' not in ck:""")
    change("        del ck", """        demo=self.base/'verified.zip'
        demo.write_bytes(bundle_zip.read('verified.zip'))
        digest=hashlib.sha256(demo.read_bytes()).hexdigest()
        trial=ck.get('trial27')
        if trial is None:
            trial=dict(arm='support',source=hashlib.sha256(self.good.read_bytes()).hexdigest(),
                       start=self.start,episodes=2**30,demos=digest,release='27.6')
        if trial.get('release')!='27.6' or trial['arm']!='support' or trial['demos']!=digest:
            raise ValueError('Wrong R27.6 state')
        (self.run/'trial.json').write_text(json.dumps(trial))
        del ck""")
    change("R26_LIMIT=str(settings['limit'])","R27_SESSION=str(settings['limit']),R27_ARM='support',R27_DEMOS=str(base/'verified.zip'),R27_FIXTURE='1'")
    change("R18 perf ","R27 perf ")
    change('release="R26",version=26','release="R27.6",version=27')
    change("best26=snapshot.get('best26')","best27=snapshot.get('best27'),trial27=snapshot.get('trial27')")
    change("R25/R26","R26/R27.6")
    change("if line.startswith(('R26 ·','R22 ·','R26 refusal'", "if line.startswith(('R27 ·','R27 native','R27 demonstrations','R22 ·','R27 refusal'")
    source=source.replace("R26 ·","R27 ·").replace("блокировки R26","блокировки R27").replace("R26 latest.pt","R27 latest.pt")
    source=source.replace('R26:','R27:').replace('изменил R26','изменил R27').replace('версий R26','версий R27').replace('R26 занят','R27 занят')
    compile(source,'runner.py','exec')
    return source


def release(base,demos,out):
    if len({base.resolve(),demos.resolve(),out.resolve()})!=3 or hashlib.sha256(demos.read_bytes()).hexdigest()!=DEMOS:
        raise ValueError("Check R26 and verified replay inputs")
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)/'experiment.zip'
        build.build(base,tmp)
        with zipfile.ZipFile(tmp) as z, zipfile.ZipFile(base) as old:
            files={k:z.read(k) for k in z.namelist() if k.startswith("trainer/")}
            files["runner.py"]=runner(old.read("runner.py").decode()).encode()
            files["verified.zip"]=demos.read_bytes()
            key="trainer/rl/dashboard.py"
            files[key]=(files[key].replace(b"m['r26Origin']",b"m['trial27']['start']")
                        .replace(b"m.get('r26Origin',m['episodes'])",b"m['trial27']['start']")
                        .replace(b"m.get('best26')",b"m.get('best27')")
                        .replace(b"m.get('control26')",b"m.get('control27')"))
            key="trainer/rl/dashboard15.html"
            files[key]=files[key].replace(b"R26",b"R27.6")
        with zipfile.ZipFile(out,'w') as z:
            for k,v in sorted(files.items()):
                z.writestr(zipfile.ZipInfo(k),v,compress_type=zipfile.ZIP_DEFLATED)
    print(out,hashlib.sha256(out.read_bytes()).hexdigest())


def notebook(template,archive,release_id,lease_id,dest):
    if not release_id or not lease_id or release_id==lease_id:
        raise ValueError("Require archive and shared lease")
    nb=json.loads(template.read_text())
    pins=dict(RELEASE=release_id,LEASE=lease_id,SHA256=hashlib.sha256(archive.read_bytes()).hexdigest())
    for i,c in enumerate(nb['cells']):
        c.update(outputs=[],execution_count=None,metadata={})
        for j,line in enumerate(c['source']):
            key=line.partition('=')[0]
            if key in pins:
                line=key+"="+repr(pins.pop(key))+"\n"
            elif i==j==0:
                line="# R27.6 · Первый старт из R26 latest.pt, далее собственный latest. Общая блокировка с R26.\n"
            else:
                line=line.replace("R26","R27.6")
            c['source'][j]=line
        compile("".join(c["source"]),"cell","exec")
    if pins:raise ValueError(pins)
    nb['metadata']={'kernelspec':{'name':'python3','display_name':'Python 3'},'accelerator':'GPU'}
    dest.write_text(json.dumps(nb,ensure_ascii=False,indent=1)+"\n")


if __name__=="__main__":
    if len(sys.argv)==4:
        release(*map(Path,sys.argv[1:]))
    else:
        _,template,archive,release_id,lease_id,dest=sys.argv
        notebook(Path(template),Path(archive),release_id,lease_id,Path(dest))
