"""Offline release checks. With an optional R25 latest.pt, verify the actual migration."""
import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch


def transport(source,root):
    import torch
    ns=dict(settings=dict(workers=2,minutes=5,dashboard=0,control=4096))
    exec(source.split('store = SafeStore(api,base,DISTRICTS)')[0],ns)
    store=ns['SafeStore']
    base=ns['DriveStore']
    assert ns['TARGET22']=='R26_multi_v1'
    class Fake(store):
        def guard(self):pass
        def resources(self,root):
            d=self.base/'hall_of_fame'/'a'
            d.mkdir(parents=True)
            (d/'board.json').write_text('{}')
        def folder(self,parent,name,create=False):return name
        def listing(self,parent,only=None):
            if parent=='notebooks':return {'R26.ipynb':dict(id='new')}
            if parent=='R25_multi_v1' or resumed:
                version='2' if changed and self.good.exists() else '1'
                return {'latest.pt':dict(id=parent,md5Checksum='fake',version=version)}
            return {}
        def download(self,item,path):
            assert item['id']==('R26_multi_v1' if resumed else 'R25_multi_v1')
            data=dict(schema='R15-trapd-1',cards=['a'],model={'a':1},opt=dict(state={1:1},param_groups=[1]),
                      step=8000,r22Origin=82000,r25Origin=116768,guardSchema=2,objective='paired24',
                      best25={'identity':'old'},districts=dict(a={}))
            if resumed:data['r26Origin']=126784
            torch.save(data,path)
    for i,(resumed,changed) in enumerate([(False,False),(True,False),(False,True)]):
        obj=Fake(None,root/str(i),['a'])
        obj.good=obj.base/'verified.pt'
        with patch.object(base,'put') as put:
            if changed:
                try:obj.restore()
                except RuntimeError as exc:assert 'Источник изменился' in str(exc)
                else:raise AssertionError('moving source')
                put.assert_not_called()
            else:
                obj.restore()
                assert obj.target=='R26_multi_v1' and obj.start==128000
                assert obj.source==('R26_multi_v1' if resumed else 'R25_multi_v1')
                assert obj.cp_id==('R26_multi_v1' if resumed else None)
                assert obj.good.read_bytes()==(obj.run/'latest.pt').read_bytes()


def migrate(path):
    import torch
    from rl import panel26,raid22,train
    torch.set_num_threads(1)
    ck=torch.load(path,map_location='cpu',weights_only=True)
    states=ck['districts']
    original=ck['r25Origin']
    target=ck['best25']
    for st in states.values():
        panel26.restore_plan(st,original)
        for info in st['catalog'].values():info['name']='renamed'
        def assess(board,mode,seeds):
            return dict(clears=0,stars=2,pct=75)
        panel26.evaluate(st,st['catalog'],st['validation'],-1,-1,assess)
    now=raid22.panel(states,list(states),-1)
    assert now['n']==128 and now['identity']==target['identity']
    net=train.Policy(len(ck['cards']))
    opt=train.restore(net,ck)
    for k,v in ck['model'].items():
        y=net.state_dict()[k]
        if k=='cues.weight':
            assert y[:,13:].count_nonzero()==0
            y=y[:,:13]
        assert torch.equal(v,y),k
    for idx,state in ck['opt']['state'].items():
        for key,value in state.items():
            y=opt.state_dict()['state'][idx][key]
            if value.shape!=y.shape:
                assert y[:,13:].count_nonzero()==0
                y=y[:,:13]
            assert torch.equal(value,y),(idx,key)
    train.restore(train.Policy(len(ck['cards'])),dict(model=net.state_dict(),opt=opt.state_dict()))
    print('R25 tensors, Adam, R26 reload, same control identity:',now['n'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('zip',type=Path)
    parser.add_argument('checkpoint',nargs='?',type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp,zipfile.ZipFile(args.zip) as z:
        root=Path(tmp)
        z.extractall(root)
        project=root/'trainer'
        sys.path.insert(0,str(project))
        env=dict(os.environ,OMP_NUM_THREADS='1',PYTHONPATH=str(project))
        subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','tests/rl'],cwd=project,check=True,env=env)
        transport(z.read('runner.py').decode(),root)
        if args.checkpoint:migrate(args.checkpoint)
