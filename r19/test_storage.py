import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
from storage import DriveStore, FOLDER, TARGET, checksum

class Fake:
    def __init__(self):
        self.data = {}
    def add(self, parent, name, body=None):
        key = str(len(self.data))
        self.data[key] = (parent,dict(id=key,name=name,version='1',mimeType=FOLDER if body is None else 'file'),body)
        return key
    def list(self,q,**kw):
        return Mock(execute=lambda **k:dict(files=[m for p,m,b in self.data.values() if p==q.split("'")[1]]))
    def create(self,body,media_body=None,**kw):
        key = self.add(body['parents'][0],body['name'])
        return self.update(key,media_body)
    def update(self,fileId,media_body,**kw):
        p,m,_ = self.data[fileId]
        if media_body:
            m.update(md5Checksum=checksum(media_body),version=str(int(m['version'])+1),mimeType='file')
            self.data[fileId]=(p,m,media_body.read_bytes())
        return Mock(execute=lambda **k:m.copy())
    def get_media(self,fileId):
        return Mock(execute=lambda **k:self.data[fileId][2])

class Test(unittest.TestCase):
    def test_roundtrip(self):
        api=Fake()
        def add(parent,name,content=b'bytes'):
            import hashlib
            key=api.add(parent,name,content)
            api.data[key][1]['md5Checksum']=hashlib.md5(content).hexdigest()
            return key
        root=api.add('root','Clash-Base-Generator')
        training=api.add(root,'training')
        old=api.add(training,'R18_multi_v1')
        original=add(old,'latest.pt')
        rt=api.add(root,'runtime')
        add(rt,'prepared-30999be-7bbc8ba4ff6c.tar.gz')
        add(rt,'api34-experimental-b979f06961249b85.tar')
        bridge=api.add(rt,'interval-60b85299c246a409c821600a8d479d7d7fa59017')
        for n in ('manifest.json','replay-worker','libclash_sim.so'):add(bridge,n)
        district=api.add(api.add(root,'hall_of_fame'),'slug')
        add(district,'board.json')
        add(api.add(district,'validation'),'hold.json')
        state=dict(step=4502,districts={'slug':{}})
        with tempfile.TemporaryDirectory() as d, patch.dict(sys.modules,{'torch':Mock(load=lambda *a,**k:state),
                'googleapiclient.http':Mock(MediaFileUpload=lambda p,**kw:Path(p))}):
            def make(n):return DriveStore(api,Path(d)/str(n),['slug'])
            s=make(0)
            s.restore()
            self.assertTrue((s.base/'hall_of_fame/slug/validation/hold.json').exists())
            (s.run/'latest.pt').write_bytes(b'next')
            (s.run/'perf.json').write_text('{"end":72032}')
            (s.run/'slug').mkdir()
            (s.run/'slug/pairs.json').write_text('[]')
            s.sync()
            t=make(1)
            t.restore()
            self.assertEqual((t.run/'latest.pt').read_bytes(),b'next')
            self.assertEqual(api.data[original][2],b'bytes')
            state['step']=1
            with self.assertRaises(ValueError):make(2).restore()
            api.data[s.cp_id][1]['version']='88'
            with self.assertRaises(RuntimeError):s.sync(True)
            del api.data[s.cp_id]
            with self.assertRaises(KeyError):make(3).restore()
    def test_notebook(self):
        def read(v):
            p=Path(__file__).resolve().parents[1]/'notebooks'/f'R{v}.ipynb'
            a,b=json.loads(p.read_text())['cells']
            return a['source'][1:],next(x for x in b['source'] if x.startswith('PAYLOAD='))
        a,b=read(18)
        self.assertEqual(([l.replace('DASHBOARD_MINUTES=10 ','DASHBOARD_MINUTES=120 ') for l in a],b),read(19))
if __name__=='__main__':unittest.main()
