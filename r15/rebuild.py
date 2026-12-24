"""Build the standalone R15 Colab notebook without changing R13 or Drive."""
import base64,json,re,zlib
from pathlib import Path

root=Path(__file__).resolve().parent
path=root.parent/'notebooks/R15.ipynb'
nb=json.loads(path.read_text())
cell=nb['cells'][1]
code=''.join(cell['source'])
match=re.search(r"^PAYLOAD='([^']+)'",code,re.M)
data=json.loads(zlib.decompress(base64.b64decode(match[1])))
for base,names in [
    (root.parent/'r13', ['rl/reactive.py','rl/terrain.py','rl/engine/capital.py',
                         'tests/rl/test_r12.py']),
    (root,['rl/lab.py','rl/perf.py','tests/rl/test_perf.py','rl/train.py','rl/objective.py','rl/raid15.py','rl/dashboard.py',
           'rl/dashboard15.html','tests/rl/test_r15.py','tests/rl/test_schedule15.py'])]:
    for name in names:
        data[name]=(base/name).read_text()
for name in ('rl/raid14.py','rl/dashboard14.html','tests/rl/test_r14.py','tests/rl/test_schedule14.py'):
    data.pop(name,None)
payload=base64.b64encode(zlib.compress(json.dumps(data,ensure_ascii=False).encode(),9)).decode()
cell['source']=code.replace(match[1],payload).splitlines(True)
for c in nb['cells']:
    c.update(outputs=[],execution_count=None,metadata={})
    compile(''.join(c['source']),str(path),'exec')
path.write_text(json.dumps(nb,ensure_ascii=False))
