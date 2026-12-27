"""Build from the immutable R24.1 Drive release with Python 3.12."""
import hashlib
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
PARENT = '09e97e283a4a807b358631bdb29f66e20a35d1787c553b676bbdc8929daba569'


def build(source, target):
    if hashlib.sha256(source.read_bytes()).hexdigest() != PARENT:
        raise ValueError('Expected r24.1.zip')
    with ZipFile(source) as z:
        files = {name: z.read(name) for name in z.namelist()}

    def change(name, *pairs):
        text = files[name].decode()
        for old, new in pairs:
            if old not in text:
                raise ValueError((name, old))
            text = text.replace(old, new)
        files[name] = text.encode()

    files['trainer/sim/zone.py'] = (HERE/'zone.py').read_bytes()
    files['trainer/tests/rl/test_zone25.py'] = (HERE/'test_zone25.py').read_bytes()
    change('trainer/rl/engine/capital.py',
           ('self.cat = serve.village_editor.catalogue()[0]',
            'self.cat = zone.with_deploy_areas(serve.village_editor.catalogue()[0], serve.DATABASE)'))
    for name in ['runner.py','trainer/rl/train.py','trainer/rl/dashboard.py','trainer/rl/dashboard15.html']:
        for key in ('R24','r24','best24','control24','start24','version=24','version===24'):
            if key.encode() in files[name]:
                change(name, (key, key.replace('24','25')))
    change('trainer/rl/train.py',
           ("new22=ck.get('objective')!=OBJECTIVE", "new22='r25Origin' not in ck"),
           ("memory.recent.extend(ck.get('demoRecent',[]))",
            "if not new22:memory.recent.extend(ck.get('demoRecent',[]))"))
    runner = files['runner.py'].decode()
    i = runner.index('            if parent:', runner.index('        watched = []'))
    j = runner.index('                if key not in files:', i)
    runner = runner[:i]+"""            for key in ('latest.pt','previous.pt'):
"""+runner[j:]
    i = runner.index("                if ck['objective']=='paired22':")
    j = runner.index('                del ck', i)
    runner = runner[:i]+"""                # An interrupted first import can leave a verified R24 copy in R25.
                if ck['objective'] != 'paired24' or not (
                    'r24Origin' in ck or (not parent and 'r25Origin' in ck)
                ):
                    raise ValueError('Expected an R24 parent or R25 checkpoint')
"""+runner[j:]
    files['runner.py'] = runner.replace('R23_1_multi_v1','R24_multi_v1').encode()
    with ZipFile(target,'w') as z:
        for name, body in sorted(files.items()):
            if name.endswith('.py'):
                compile(body, name, 'exec')
            z.writestr(ZipInfo(name), body, compress_type=ZIP_DEFLATED)
    print(hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == '__main__':
    build(Path('r24.1.zip'), Path('r25.zip'))
