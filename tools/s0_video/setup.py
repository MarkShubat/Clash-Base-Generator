"""Rebuild the isolated Linux S0 runtime from pinned local inputs."""
import ast, base64, hashlib, json, shutil, sys, tarfile, zlib
from pathlib import Path

src, dest = map(Path, sys.argv[1:])
files = {
    'src.tgz':'b1bdb2d5cbb7715a1de372c2cac0c0ef6fc5f1c04286200605cd6ad839bb333a',
    'eng.tgz':'7bbc8ba4ff6cf47c337139efb672a9a7a6a743cd8de46be94ca43fe89be7a52e',
    'api.tar':'4a89aa83476bcd205ac444f028b98959e7eb8e3e0979cbf8b5877615743cb01f',
    'replay-worker':'ec0c9d1fedfa62ccf66843979825c41f9f896dac9f0693c208da8a4791faaef7',
    'libclash_sim.so':'423a0e331737be07edf56cb42f501d54826ddc6d02eb333fb3c0ef0ef8836085',
}
for name, digest in files.items():
    with (src/name).open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=digest:
            raise ValueError(name)
cells=json.loads((src/'R11.ipynb').read_bytes())['cells']
line=next(line for c in cells for line in ''.join(c['source']).splitlines() if line.startswith('PAYLOAD='))
data=json.loads(zlib.decompress(base64.b64decode(ast.literal_eval(line.split('=',1)[1]))))
if hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()!='ba0ff9f2e56800fc1e4a26383172382c8ebf4830dc13e09c56af577d8ac2889d':
    raise ValueError('R11 payload mismatch')
dest.mkdir()
with tarfile.open(src/'src.tgz') as arc:
    arc.extractall(dest/'upstream', filter='data')
root=next((dest/'upstream').iterdir())
for name in ['tools','examples']:
    (root/name).rename(dest/name)
for name,folder in [('eng.tgz',dest),('api.tar',dest/'api')]:
    with tarfile.open(src/name) as arc:
        links = [m for m in arc if m.issym() and m.linkname.startswith("/")]
        arc.extractall(folder,members=[m for m in arc if m not in links],filter="data")
        for m in links:
            target=folder/m.name
            if not target.resolve().is_relative_to(folder.resolve()): raise ValueError(m.name)
            target.symlink_to(m.linkname)
for path,body in data.items():
    out=dest/path
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(body)
here=Path(__file__).resolve().parent
shutil.copy(here.parent/'skeleton_s0.py',dest/'tools')
shutil.copytree(here,dest/'tools/s0_video',ignore=shutil.ignore_patterns('__pycache__'))
bundle=dest/'api/b'
(dest/'.tools/game-runtime/19.32.4').rename(bundle)
shutil.copyfile(src/'libclash_sim.so',bundle/'lib/libclash_sim.so')
shutil.copyfile(src/'replay-worker',bundle/'replay-worker')
(bundle/'replay-worker').chmod(0o755)
worker=dest/'worker'
worker.write_text("""#!/bin/bash
set -eu
cd "$(dirname "$0")"
export LD_LIBRARY_PATH=/b/lib:/apex/com.android.i18n/lib64
exec unshare -Urnm chroot api /apex/com.android.runtime/bin/linker64 /b/replay-worker /b/lib/libg.so /b/assets
""")
worker.chmod(0o755)
