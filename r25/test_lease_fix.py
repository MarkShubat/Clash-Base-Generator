import time, threading, uuid, sys, types
from contextlib import contextmanager
from unittest.mock import Mock, patch as mockpatch
from pathlib import Path
from lease_fix import patch
import zipfile
source = patch(zipfile.ZipFile(sys.argv[1]).read('runner.py').decode())
compile(source,'runner.py','exec')
exec(source[source.index('TTL = 300'):source.index('    @contextmanager',source.index('class Lease:'))])
errors = types.ModuleType('requests.exceptions')
errors.Timeout, errors.ConnectionError = TimeoutError, ConnectionError
with mockpatch.dict(sys.modules, {'requests.exceptions':errors}), mockpatch('time.sleep'):
    for case in ('before','after','412','foreign','expired','persistent','get'):
        http=Mock()
        lease=Lease(http,'id')
        lease._deadline=time.monotonic()+200
        def read(tag,owner,ttl):
            r=Mock()
            r.json.return_value=dict(etag=tag,labels=dict(trashed=False),properties=[
                dict(key=k,value=v,visibility='PUBLIC') for k,v in
                [('owner',owner),('expires',str(int(time.time())+ttl))]])
            return r
        fresh='a' if case=='before' else 'b'
        http.get.side_effect=[TimeoutError() if case=='get' else read('a',lease.owner,200)]+[
            read(fresh,'other' if case=='foreign' else lease.owner,0 if case=='expired' else 240)]*2
        ok=Mock(status_code=200)
        http.patch.side_effect=([TimeoutError()]*3 if case=='persistent' else [ok] if case=='get'
            else [Mock(status_code=412) if case in ('412','foreign') else TimeoutError(),ok])
        try:
            lease.change('renew')
            lease.check()
            assert case in ('before','after','412','get')
            assert http.patch.call_args.kwargs['headers']['If-Match']==fresh
        except (RuntimeError,TimeoutError):
            assert case in ('foreign','expired','persistent') and lease._failure
            assert http.patch.call_count==(3 if case=='persistent' else 1)
        print(case,'OK')
