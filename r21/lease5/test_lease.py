"""Test the actual packaged runner without credentials or Drive writes."""
import hashlib
import json
import sys
import tempfile
import time
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
import build

archive = Path(sys.argv.pop(1))
temp = tempfile.TemporaryDirectory()
out = Path(temp.name) / "release.zip"
digest = build.build(archive, out)
with zipfile.ZipFile(out) as z:
    runner = z.read("runner.py")
ctx = dict(settings=dict(minutes=600, workers=2, dashboard=120))
exec(runner.split(b'store = SafeStore(')[0], ctx)
Lease = ctx['Lease']

class FakeServer:
    def __init__(self):
        self.lock = threading.Lock()
        self.props = {}
        self.rev = 0
        self.bad = False
        self.renewed = threading.Event()
    def get(self,*args,**kw):
        with self.lock:
            p = [dict(key=k,value=v,visibility="PUBLIC") for k,v in self.props.items()]
            meta = dict(etag=f'"{self.rev}"', labels=dict(trashed=False), properties=p)
            return Mock(json=lambda:meta, headers={})
    def patch(self,url,headers,json,timeout):
        with self.lock:
            if self.bad:
                raise OSError('network lost')
            if headers['If-Match'] != f'"{self.rev}"':
                return Mock(status_code=412)
            self.props = {p['key']:p['value'] for p in json['properties']}
            self.rev += 1
            if self.rev > 1:
                self.renewed.set()
            return Mock(status_code=200)

class Test(unittest.TestCase):
    def test_5min(self):
        server = FakeServer()
        a,b = Lease(server,"id"),Lease(server,"id")
        before = int(time.time())
        a.change('take')
        self.assertIn(int(server.props['expires'])-before,(300,301))
        with self.assertRaises(RuntimeError):
            b.change('take')
        a.change('free')
        b.change('take')
        with self.assertRaises(RuntimeError):
            a.change('renew')
        with self.assertRaises(RuntimeError):
            a.change('free')
        self.assertEqual(server.props['owner'],b.owner)
        b.change('free')

    def test_heartbeat_even_without_saves(self):
        server = FakeServer()
        a = Lease(server,"id")
        original = ctx['HEARTBEAT']
        ctx['HEARTBEAT'] = .015
        try:
            with a.held():
                self.assertTrue(server.renewed.wait(1))
                a.check()
                self.assertGreaterEqual(server.rev, 2)
            self.assertEqual(server.props['expires'],'0')
            n = server.rev
            time.sleep(.06)
            self.assertEqual(server.rev,n)
        finally:
            ctx['HEARTBEAT'] = original

    def test_fail_closed(self):
        server = FakeServer()
        a = Lease(server,"id")
        original = ctx['HEARTBEAT']
        ctx['HEARTBEAT'] = .02
        try:
            with a.held():
                server.bad = True
                deadline = time.monotonic() + 1
                while a._failure is None and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertIsNotNone(a._failure)
                with self.assertRaises(RuntimeError):
                    a.check()
                with self.assertRaises(RuntimeError):
                    a.change('renew')
                server.bad = False
            self.assertEqual(server.props['expires'],'0')
        finally:
            ctx['HEARTBEAT'] = original

    def test_expiry(self):
        server = FakeServer()
        a,b = Lease(server,"id"),Lease(server,"id")
        a.change('take')
        server.props['expires'] = '0'
        a._deadline = time.monotonic() - .1
        b.change('take')
        with self.assertRaises(RuntimeError):
            a.check()
        with self.assertRaises(RuntimeError):
            a.change('renew')
        self.assertEqual(server.props['owner'],b.owner)
        b.change('free')

    def test_stop_between_upload_chunks(self):
        api = Mock()
        with tempfile.TemporaryDirectory() as d, patch.dict(sys.modules,{
                'googleapiclient.http': Mock(MediaFileUpload=lambda p, **kw:Path(p))}):
            store = ctx['DriveStore'](api,Path(d),[])
            store.target = "folder"
            store.listing = Mock(return_value={})
            store.lease = Mock()
            store.lease.check.side_effect = [None, RuntimeError("lost lease")]
            request = api.create.return_value
            request.next_chunk.return_value = (object(),None)
            p = Path(d)/"metrics.json"
            p.write_text("{}")
            with self.assertRaisesRegex(RuntimeError,"lost lease"):
                store.put(Path("metrics.json"),p)
            request.next_chunk.assert_called_once_with(num_retries=1)

    def test_notebook_pins_only_new_transport(self):
        source = Path(temp.name)/"source.ipynb"
        dest = Path(temp.name)/"test.ipynb"
        cells = [
            {"source":["# R21.4.1\nFOCUS = [60, 65, 70]\n"]},
            {"source":[f"RELEASE='old'\nSHA256={build.BASE!r}\nLEASE='same'\n",
                       "launch(book_id='old-book')\n"]},
        ]
        source.write_text(json.dumps({"cells":cells}))
        build.notebook(source,dest,out,"new-release","new-book")
        nb = json.loads(dest.read_text())
        self.assertIn("FOCUS = [60, 65, 70]","".join(nb["cells"][0]["source"]))
        code = "".join(nb["cells"][1]["source"])
        self.assertIn(f"SHA256={digest!r}",code)
        self.assertIn("LEASE='same'",code)
        self.assertIn("book_id='new-book'",code)

    def test_reproducible_and_unchanged_trainer(self):
        again = Path(temp.name)/"again.zip"
        self.assertEqual(build.build(archive,again),digest)
        with zipfile.ZipFile(archive) as old, zipfile.ZipFile(out) as new:
            self.assertEqual(set(old.namelist()),set(new.namelist()))
            for name in old.namelist():
                if name != "runner.py":
                    self.assertEqual(old.read(name),new.read(name),name)

if __name__ == '__main__':
    unittest.main()
