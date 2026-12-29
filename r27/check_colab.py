"""Offline transport checks against private R26 and R27.6 smoke checkpoints."""
from pathlib import Path
import json
import shutil
import sys
import tempfile
import zipfile
import torch


def check(bundle, original, resumed):
    with zipfile.ZipFile(bundle) as z, tempfile.TemporaryDirectory() as tmp:
        ns=dict(bundle_zip=z,settings=dict(workers=2,minutes=5,dashboard=0,control=4096))
        src=z.read("runner.py").decode()
        assert "line.startswith('R27 perf ')" in src
        exec(src.split("\nstore = SafeStore(",1)[0],ns)
        target=ns['TARGET22']
        assert target=='R27_6_multi_v1'
        own={}
        writes=[]
        def put(self,rel,path):
            writes.append((self.target,str(rel)))
        ns["DriveStore"].put=put

        class Store(ns["SafeStore"]):
            def folder(self,parent,name,*args):
                return name
            def listing(self,parent,only=None):
                if parent=="notebooks":
                    return {"R27_6.ipynb":{"id":"book"}}
                if parent=="R26_multi_v1":
                    return {"latest.pt":{"id":"old","version":"1"}}
                assert parent==target
                return own
            def guard(self):
                assert self.target==target
            def download(self,item,path):
                shutil.copyfile(original if item["id"]=="old" else Path(tmp)/"local.pt",path)
            def resources(self,root):
                for name in self.districts:
                    d=self.base/'hall_of_fame'/name
                    d.mkdir(parents=True)
                    (d/'fixture.json').write_text('{}')

        def start(name):
            store=Store(None,Path(tmp)/name,ns["DISTRICTS"])
            store.restore()
            assert store.run.name=='R27_support'
            return json.loads((store.run/'trial.json').read_text())
        trial=start('initial')
        assert writes==[(target,'previous.pt')]
        ck=torch.load(resumed,weights_only=True,map_location='cpu')
        assert ck['trial27']['start']==trial['start'] and ck['trial27']['arm']=='support'
        ck['trial27']=trial
        torch.save(ck,Path(tmp)/'local.pt')
        own.update({'latest.pt':dict(id='new',version='2',md5Checksum='fixture'),'previous.pt':{}})
        assert start('next')==trial
        del own['latest.pt']
        own['metrics.json']={}
        try:
            start('missing')
        except RuntimeError as error:
            assert 'Автооткат' in str(error)
        else:
            raise AssertionError("Missing checkpoint accepted")
        assert len(writes)==1
        print('Offline restore, resume and rollback guard OK')


if __name__=='__main__':
    check(*map(Path,sys.argv[1:]))
