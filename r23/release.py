"""Run after build.py r22.zip candidate. Use R22 notebook as template."""
from pathlib import Path
from zipfile import ZipFile
import sys,json,hashlib

src,candidate,book,*ids=sys.argv[1:]
with ZipFile(src) as old, ZipFile('r23.zip','w') as new:
    for item in old.infolist():
        name=item.filename
        if name=='runner.py':
            s=old.read(name).decode()
            s=s[:s.index('    def start_revision')] + s[s.index('    def restore'):]
            s=s.replace('R22','R23').replace('r22-lease','r23-lease')
            s=s[:s.index('            try:\n                self.start_revision')] + """            folder = self.folder(training,'R22_multi_v1')
            sources.append(('R22_multi_v1',folder,self.listing(folder)))
""" + s[s.index('        watched = []'):]
            s=s[:s.index("                if name=='R20_multi_v1'")] + """                import torch
                if torch.load(tmp,map_location='cpu',weights_only=True)['objective']!='paired22':
                    raise ValueError('Expected paired22')
""" + s[s.index('                if episodes < floor:'):]
            s=s.replace('floor = 74784','floor = 88832').replace("env.update(R15_COMPARE=", "env.update(R23_TRACE='1',R15_COMPARE=").replace("line.startswith(('R23 ·',","line.startswith(('R23 ·','R22 ·','R23 refusal',")
        else:
            s=(Path(candidate)/name).read_text()
            if name=='trainer/rl/train.py':
                s=s.replace('return time.monotonic()-start<duration or step-last<len(active)','return (step-last)*B < 2048 and (time.monotonic()-start<duration or step-last<len(active))')
                assert '(step-last)*B < 2048' in s
        if name.endswith('.py'):
            compile(s,name,'exec')
        new.writestr(item,s.encode())
digest=hashlib.sha256(Path('r23.zip').read_bytes()).hexdigest()
print(digest)
if ids:
    release,lease=ids
    nb=json.loads(Path(book).read_bytes())
    for i,c in enumerate(nb['cells']):
        s=''.join(c['source']).replace('R22','R23').replace('10 часов на CPU','до 2048 эпизодов за запуск, максимум 10 часов на CPU').replace('первого запуска R23','первого запуска R22')
        if i:
            s=f'RELEASE={release!r}\nSHA256={digest!r}\nLEASE={lease!r}\n'+s.split('\n',5)[5]
            s=s.replace(',start_file=START_FILE,start_revision=START_REVISION','')
            assert 'START_' not in s
        compile(s,'launch','exec')
        c.update(source=s.splitlines(True),outputs=[],execution_count=None)
    Path('R23.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=1)+'\n')
