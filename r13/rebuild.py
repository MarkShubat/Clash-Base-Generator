"""Refresh the Colab payload from the reviewed R13 overlay. No Drive access."""
import base64,json,re,zlib
from pathlib import Path
root=Path(__file__).resolve().parent
file=root.parent/'notebooks/R13.ipynb'
nb=json.loads(file.read_text())
cell=nb['cells'][1]
code=''.join(cell['source'])
match=re.search(r"^PAYLOAD='([^']+)'",code,re.M)
data=json.loads(zlib.decompress(base64.b64decode(match[1])))
# Never silently fall back to stale copies of these runtime modules.
for name in ("rl/terrain.py", "rl/engine/capital.py"):
    if not (root/name).is_file():
        raise FileNotFoundError(root/name)
for folder in ('rl','tests'):
    for p in sorted((root/folder).rglob('*')):
        if p.suffix in ('.py','.html'):
            data[p.relative_to(root).as_posix()]=p.read_text()
payload=base64.b64encode(zlib.compress(json.dumps(data,ensure_ascii=False).encode(),9)).decode()
cell['source']=code.replace(match[1],payload).splitlines(True)
for c in nb['cells']:
    c.update(outputs=[],execution_count=None,metadata={})
    compile(''.join(c['source']),str(file),'exec')
file.write_text(json.dumps(nb,ensure_ascii=False))
