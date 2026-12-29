"""Build a private R27 trainer from the exact R26 HOF archive (Python 3.11+, patch)."""
import argparse
import hashlib
import subprocess
import tempfile
import zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE='4cc5cd82d65d7b2c03b7c2881bb1dc9137b15ace37f2580f5045450ce0758503'


def build(source,dest):
    if source.resolve()==dest.resolve() or hashlib.sha256(source.read_bytes()).hexdigest()!=BASE:
        raise ValueError('Expected pinned r26_hof.zip and a separate destination')
    with tempfile.TemporaryDirectory() as work,zipfile.ZipFile(source) as bundle:
        root=Path(work)
        bundle.extractall(root)
        subprocess.run(['patch','-p1','--batch','--fuzz=0','-i',str(HERE/'release.patch')],
                       cwd=root,check=True)
        files={n:(root/n).read_bytes() for n in bundle.namelist()}
        del files["runner.py"]  # Never ship the R26 Drive writer.
        for tool in ("experiment.py","compare.py","native.py","inbox.py","execution_report.py","README.md"):
            files[tool]=(HERE/tool).read_bytes()
        for module in HERE.glob("*27.py"):
            folder = "tests/rl" if module.name.startswith("test_") else "rl"
            files[f"trainer/{folder}/{module.name}"] = module.read_bytes()
        assert files["trainer/rl/hof.json"] == bundle.read("trainer/rl/hof.json")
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
    parser.add_argument('dest',type=Path,nargs='?',default=Path('r27.zip'))
    args=parser.parse_args()
    build(args.source,args.dest)
