"""Offline release checks, including restore without Drive access."""
import hashlib
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

archive = Path('r25.zip')
book = json.loads(Path('notebooks/R25.ipynb').read_text())
env = {}
for i, cell in enumerate(book['cells']):
    source = ''.join(cell['source'])
    compile(source, 'cell', 'exec')
    if i == 0:
        exec(source, env)
    else:
        assert "SHA256='"+hashlib.sha256(archive.read_bytes()).hexdigest()+"'" in source
with ZipFile(archive) as z:
    runner = z.read('runner.py').decode()
    assert 'R25_LIMIT' in runner and 'R25_LIMIT' in z.read('trainer/rl/train.py').decode()
ctx = dict(settings=env['CONFIG'])
exec(runner.split('store = SafeStore(api,base,DISTRICTS)')[0], ctx)
assert ctx['TARGET22'] == 'R25_multi_v1'
assert "R25.ipynb" in runner
Store = ctx['SafeStore']


def exercise(own=False, broken=False, changed=False):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        store = Store(None, root, ['park'])
        folder = root/'hall_of_fame/park'
        folder.mkdir(parents=True)
        (folder/'sample.json').write_text('{}')
        written = []
        store.folder = lambda parent, name, *args: name
        store.guard = lambda: None
        store.resources = lambda root: None
        store.write_checkpoint = lambda path: written.append(path.read_bytes())
        store.download = lambda item, dest: dest.write_text(item['id'])
        source = 'R25_multi_v1' if own else 'R24_multi_v1'
        reads = []

        def listing(folder, *args):
            if folder == 'notebooks':
                return {'R25.ipynb':dict(id='book')}
            if folder != source:
                return {}
            reads.append(folder)
            return {name:dict(id=name,version=str(len(reads) if changed else 1))
                    for name in ['latest.pt','previous.pt','best.pt']}

        def fake(path, **opts):
            if broken and path.read_text() == 'latest.pt':
                raise ValueError('broken')
            return dict(schema='R15-trapd-1',model=[1],opt=dict(state=[1],param_groups=[1]),
                        cards=['unit'],objective='paired24',districts={'park':{}},step=7274,
                        guardSchema=2,r22Origin=82000,**{('r25Origin' if own else 'r24Origin'):102480})

        store.listing = listing
        with patch('torch.load',fake), patch.object(ctx['DriveStore'],'put') as backup:
            try:
                store.restore()
            except RuntimeError as exc:
                assert changed and 'Источник изменился' in str(exc) and not written
                return
        assert backup.call_count == int(not own)
        assert not changed and store.source == source and store.recovered == broken
        assert store.start == 116384
        assert written == ([b'previous.pt'] if broken else [] if own else [b'latest.pt'])


for own in [False,True]:
    exercise(own)
    exercise(own,broken=True)
    exercise(own,changed=True)
