"""Build R26.ipynb using an uploaded archive ID and the shared R25 lease ID."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import re
import zipfile


def build(archive,release,lease,dest):
    if not release or not lease or release==lease:
        raise ValueError('Separate archive and shared lease IDs required')
    with zipfile.ZipFile(archive) as z:
        if b"TARGET22 = 'R26_multi_v1'" not in z.read('runner.py'):
            raise ValueError('Expected R26')
    book=json.loads((Path(__file__).resolve().parents[1]/'notebooks/R25.ipynb').read_text())
    pins=dict(RELEASE=release,LEASE=lease,SHA256=sha256(archive.read_bytes()).hexdigest())
    for i,cell in enumerate(book['cells']):
        cell.update(metadata={},outputs=[],execution_count=None)
        src=''.join(cell['source']).replace('R25','R26')
        if i==0:
            src=('# R26 · Первый старт из R25 latest.pt, далее из R26 latest.pt. Общая блокировка с R25.\n'
                 +src.split('\n',1)[1])
        else:
            for k,v in pins.items():
                src,n=re.subn('^'+k+'=.*',lambda _:k+'='+repr(v),src,flags=re.M)
                if n!=1:raise ValueError(k)
        compile(src,'cell','exec')
        cell['source']=src.splitlines(True)
    dest.write_text(json.dumps(book,ensure_ascii=False,indent=1)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('release',help='r26.zip Drive ID')
    p.add_argument('lease',help='existing r25-lease.json Drive ID')
    args=p.parse_args()
    build(Path('r26.zip'),args.release,args.lease,Path('notebooks/R26.ipynb'))
