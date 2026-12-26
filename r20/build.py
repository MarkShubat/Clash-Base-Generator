"""Freeze the R19 trainer into a deterministic zip. No secrets at build time."""
import ast, base64, hashlib, json, sys, textwrap, zipfile, zlib
from pathlib import Path

here = Path(__file__).resolve().parent
books = here.parent/'notebooks'
nb = json.loads((books/'R19.ipynb').read_text())
cfg, cell = nb['cells']
src = ''.join(cell['source'])
storage = (here.parent/'r19/storage.py').read_text()
assert storage in src
payload = ast.literal_eval(next(l for l in src.splitlines() if l.startswith('PAYLOAD=')).split('=',1)[1])
files = json.loads(zlib.decompress(base64.b64decode(payload)))
assert all(not Path(p).is_absolute() and '..' not in Path(p).parts for p in files)
config = ''.join(cfg['source'][1:]).replace('MINUTES=600',"MINUTES=settings['minutes']").replace(
    "int(os.getenv('R15_WORKERS','2'))","settings['workers']").replace('DASHBOARD_MINUTES=120',"DASHBOARD_MINUTES=settings['dashboard']")
runner = config + src[:src.index(storage)] + storage[storage.index('import hashlib'):storage.index('def connect')] + storage[storage.index('def checksum'):]
runner = runner[:runner.index('    def restore(')] + runner[runner.index('    def guard('):]
runner += '\n' + (here/'runtime.py').read_text()
runner += '\n    def resources(self,root):\n' + storage[storage.index('        runtime ='):storage.index('        if self.listing(source)')]
runner += """
store = SafeStore(api,base,DISTRICTS)
store.cache = cache_dir
store.lease = Lease(session,lease_id)
with store.lease.held():
    store.restore()
"""
body = src[src.index('src=base'):src.index('workspace.cleanup()')]
body = ''.join(l for l in body.splitlines(True) if not l.startswith('PAYLOAD='))
body = body.replace('    import base64,zlib','').replace(
    'for path,body in json.loads(zlib.decompress(base64.b64decode(PAYLOAD))).items():',
    """for entry in bundle_zip.namelist():
        if not entry.startswith('trainer/'):continue
        path=entry[8:]
        body=bundle_zip.read(entry).decode()""")
body = body.replace("    store.guard()\n    store.put(P('status.json'),out)",
                    "    store.report('running',msg)").replace("    stage('Ошибка на этапе '+r.get('stage','старт'))",
                    "    store.report('failed',r.get('stage','start'),sys.exc_info()[0].__name__)")
body = body.replace("    run('curl'", "    cached_engine=cache_dir/(sha+'.tgz')\n    if not cached_engine.exists():\n        run('curl'").replace(
    "    run('tar','-xzf',d/'engine.tgz'", """        (d/'engine.tgz').replace(cached_engine)
    run('tar','-xzf',cached_engine""")
runner += textwrap.indent(body,'    ')
assert 'PAYLOAD' not in runner and 'base64' not in runner and 'store.report(' in runner
compile(runner,'runner.py','exec')
def build(out):
    with zipfile.ZipFile(out,'w') as z:
        for path,body in sorted({'runner.py':runner,**{'trainer/'+k:v for k,v in files.items()}}.items()):
            z.writestr(zipfile.ZipInfo(path),body,compress_type=zipfile.ZIP_DEFLATED)
    return hashlib.sha256(out.read_bytes()).hexdigest()

if __name__=='__main__':
    out = Path(sys.argv[1])
    digest = build(out)
    print(digest,len(files))
    if len(sys.argv)>2:
        pin = json.loads(Path(sys.argv[2]).read_text())
        assert digest == pin['sha256']
        cfg['source'] = ["# R20 · продолжение через Drive API · R19_DRIVE_OAUTH\n",
                         "CONFIG = dict(minutes=600, workers=2, dashboard=120)\n"]
        auth = storage[storage.index('def connect'):storage.index('def checksum')].replace(
            'cache_discovery=False).files()', 'cache_discovery=False).files(), AuthorizedSession(creds)')
        code = f"RELEASE={pin['id']!r}\nSHA256={digest!r}\nLEASE={pin['lease']!r}\n" + auth + (here/'bootstrap.py').read_text()
        compile(code,'bootstrap','exec')
        cell['source'] = code.splitlines(True)
        (books/'R20.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=1)+'\n')
