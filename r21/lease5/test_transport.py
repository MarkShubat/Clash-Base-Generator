import hashlib, json, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch, Mock
import build
sys.path.insert(0,str(build.HERE.parents[1]/"r19"))
from test_storage import Fake as OriginalFake
class Fake(OriginalFake):
    def update(self, *args, **kwargs):
        request = super().update(*args, **kwargs)
        request.next_chunk.side_effect = lambda **kw: (None, request.execute())
        return request
ctx = dict(settings=dict(minutes=600, workers=2, dashboard=120))
archive=Path(sys.argv.pop(1))
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)/'r21.zip'
    digest=build.build(archive,out)
    with zipfile.ZipFile(out) as z:
        runner=z.read('runner.py').decode()
exec(runner.split('store = SafeStore(')[0],ctx)
Lease, Store = ctx['Lease'],ctx['SafeStore']


class Tests(unittest.TestCase):
    def test_archive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'r20.zip'
            self.assertEqual(build.build(archive,p),digest)

    def test_exclusion(self):
        http=Mock()
        meta={'labels':{'trashed':False},'etag':'"v1"'}
        http.get.return_value.json.side_effect=lambda:json.loads(json.dumps(meta))
        http.get.return_value.headers={}
        def update(url,headers,json,timeout):
            self.assertEqual(headers,{'If-Match':'"v1"'})
            meta.update(json)
            return Mock()
        http.patch.side_effect=update
        a,b=Lease(http,'id'),Lease(http,'id')
        a.change('take')
        with self.assertRaises(RuntimeError):b.change('take')
        meta['properties'][1]['value']='0'
        with b.held():
            with self.assertRaises(RuntimeError):a.change('renew')
        http.patch.side_effect=OSError('412')
        with self.assertRaises(OSError):a.change('take')

    def test_missing_tag_and_race(self):
        http=Mock()
        http.get.return_value.headers={}
        meta={'labels':{'trashed':False}}
        http.get.return_value.json.return_value=meta
        a,b=Lease(http,'id'),Lease(http,'id')
        with self.assertRaisesRegex(RuntimeError,'ETag'):a.change('take')
        http.patch.assert_not_called()
        meta['etag']='"v1"'
        # Both reads see v1. The server accepts exactly one conditional write.
        versions=['"v1"']
        def cas(url,headers,**kw):
            self.assertIn('/v2/files/',url)
            ok=headers['If-Match']==versions[-1]
            if ok:versions.append('"v2"')
            return Mock(status_code=200 if ok else 412)
        http.patch.side_effect=cas
        a.change('take')
        with self.assertRaisesRegex(RuntimeError,'Другой процесс'):b.change('take')
        self.assertEqual(len(versions),2)

    def test_resume(self):
        api=Fake()
        def get(fileId,fields):
            parent,meta,_=api.data[fileId]
            return Mock(execute=lambda **kw:dict(meta,parents=[parent],trashed=False))
        api.get=get
        root=api.add('root','Clash-Base-Generator')
        training=api.add(root,'training')
        def add(parent,name,body):
            key=api.add(parent,name,body)
            api.data[key][1]['md5Checksum']=hashlib.md5(body).hexdigest()
            return key
        old=add(api.add(training,'R18_multi_v1'),'latest.pt',b'4502')
        newer=add(api.add(training,'R20_multi_v1'),'latest.pt',b'4703')
        def load(path,**kwargs):
            return dict(step=int(path.read_bytes()),schema='R15-trapd-1',model={'x':1},
                        opt=dict(state={1:1},param_groups=[1]),cards=['a'],objective='paired_recent200_v1',districts={'q':{}})
        with tempfile.TemporaryDirectory() as d, patch.dict(sys.modules,{
                'torch':Mock(load=load),'googleapiclient.http':Mock(MediaFileUpload=lambda p,**kw:Path(p))}):
            def restore(i):
                s=Store(api,Path(d)/str(i),['q'])
                s.cache=Path(d)/'cache'
                s.lease=Mock()
                hall=s.base/'hall_of_fame'/'q'
                hall.mkdir(parents=True)
                (hall/'board.json').write_text('{}')
                s.resources=Mock()
                s.restore()
                return s
            s=restore(1)
            self.assertEqual(s.start,4703*16)
            api.data[s.cp_id][1]['version']='8'
            s.report('running','init')
            self.assertEqual(s.version,'8')
            original=api.list
            def delayed(**kw):
                rows=original(**kw).execute()['files']
                return Mock(execute=lambda **k:dict(files=[m for m in rows if m['id']!=s.cp_id]))
            with patch.object(api,'list',side_effect=delayed):
                s.guard()
            with patch.object(api,'get',return_value=Mock(execute=lambda **kw:dict(
                    api.data[s.cp_id][1],id='replacement',parents=[s.target],trashed=False))):
                with self.assertRaises(RuntimeError):s.guard()
            (s.run/'latest.pt').write_bytes(b'4704')
            (s.run/'perf.json').write_text(json.dumps(dict(start=s.start,end=4704*16,elapsed=10)))
            s.sync(True)
            files=s.listing(s.target)
            self.assertEqual(api.data[files['previous.pt']['id']][2],b'4703')
            self.assertEqual(json.loads(api.data[files['status.json']['id']][2])['state'],'completed')
            self.assertEqual(restore(2).start,4704*16)
            broken=Path(d)/'broken'
            broken.write_bytes(b'bad')
            api.update(files['latest.pt']['id'],broken)
            with self.assertRaises(RuntimeError):s.guard()
            recovered=restore(3)
            self.assertTrue(recovered.recovered)
            self.assertEqual(recovered.start,4703*16)
            self.assertEqual((api.data[old][2],api.data[newer][2]),(b'4502',b'4703'))
            for name in ['latest.pt','previous.pt']:
                api.update(files[name]['id'],broken)
            with self.assertRaises(ValueError):restore(4)

if __name__=='__main__':
    unittest.main()

