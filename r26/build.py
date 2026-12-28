"""Build a private R26 release from the exact R25.1.1 archive (Python 3.11+, patch)."""
import argparse
import hashlib
import subprocess
import tempfile
import zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE='62870f54a0ddadc987d5af1e0991bc63ac02c7ff819d2d0bde47cf291f644dab'


def build(source,dest):
    if source.resolve()==dest.resolve() or hashlib.sha256(source.read_bytes()).hexdigest()!=BASE:
        raise ValueError('Expected pinned r25.1.1.zip and a separate destination')
    with tempfile.TemporaryDirectory() as work,zipfile.ZipFile(source) as bundle:
        root=Path(work)
        bundle.extractall(root)
        subprocess.run(['patch','-p1','--batch','--fuzz=0','-i',str(HERE/'release.patch')],
                       cwd=root,check=True)
        files={n:(root/n).read_bytes() for n in bundle.namelist()}
        for target in ('rl/timing.py','rl/panel26.py','rl/late_check.py','tests/rl/test_r26.py'):
            files['trainer/'+target]=(HERE/Path(target).name).read_bytes()
        for name in ('objective','raid22','waves','transfer'):
            key='trainer/rl/'+name+'.py'
            if files[key]!=bundle.read(key):
                raise ValueError('Unexpected change to '+key)
        for name,data in files.items():
            if name.endswith('.py'):compile(data,name,'exec')
        tmp=dest.with_suffix('.zip.part')
        with zipfile.ZipFile(tmp,'w') as out:
            for name,data in sorted(files.items()):
                out.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED)
        tmp.replace(dest)
    print(dest,hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('dest',type=Path,nargs='?',default=Path('r26.zip'))
    args=parser.parse_args()
    build(args.source,args.dest)
