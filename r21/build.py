"""Build from the pinned private R20.2 release and the clean R20 notebook."""
from pathlib import Path
import hashlib, json, subprocess, sys, tempfile, zipfile
HERE = Path(__file__).resolve().parent
def build(archive, output):
    raw = archive.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '822c5f615d7b6e2c791598c8654aeaf7bdc1e4570294249546ce6c5a21c1ea9e':
        raise ValueError('Expected R20.2')
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(archive) as z:
            z.extractall(tmp)
        subprocess.run(['git','apply','--no-index','--whitespace=error',str(HERE/'trainer.patch')],cwd=tmp,check=True)
        (Path(tmp)/'trainer/tests/rl/test_clear.py').write_bytes((HERE/'test_clear.py').read_bytes())
        (Path(tmp)/"trainer/rl/cliffs.py").write_bytes((HERE/"cliffs.py").read_bytes())
        (Path(tmp)/'trainer/rl/focus.py').write_bytes((HERE/'focus.py').read_bytes())
        with zipfile.ZipFile(output,'w') as z:
            for p in sorted(Path(tmp).rglob('*')):
                if p.is_file():
                    name=p.relative_to(tmp).as_posix()
                    if p.suffix=='.py':
                        compile(p.read_bytes(),name,'exec')
                    z.writestr(zipfile.ZipInfo(name),p.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
    return hashlib.sha256(output.read_bytes()).hexdigest()

def notebook(src, dest, digest, pin):
    nb=json.loads(src.read_text())
    config,code=nb['cells']
    config['source']=((HERE/'config.py').read_text()+'\n'+(HERE/'focus.py').read_text().split('def read_saved')[0]+"print('Свободный выбор (%)',validate(FOCUS))\n").splitlines(True)
    body=''.join(code['source'])
    assert body.startswith('RELEASE=') and 'def launch()' in body
    body=body.split('\n',3)[3].replace('R20','R21').replace('r20-cache','r21-cache')
    body=f"RELEASE={pin['id']!r}\nSHA256={digest!r}\nLEASE={pin['lease']!r}\n"+body
    body=body.replace('settings=CONFIG)',"settings=CONFIG,focus_rows=FOCUS,book_id="+repr(pin.get('book','PRIVATE_BOOK_ID'))+")")
    compile(body,'bootstrap','exec')
    code['source']=body.splitlines(True)
    for cell in nb['cells']:
        cell.update(execution_count=None,outputs=[],metadata={})
    nb['metadata']={'kernelspec':{'name':'python3','display_name':'Python 3'}}
    dest.write_text(json.dumps(nb,ensure_ascii=False,indent=1)+'\n')

if __name__=='__main__':
    archive,out,*extra=map(Path,sys.argv[1:])
    digest=build(archive,out)
    print(digest)
    if extra:
        src,dest,pin=extra
        notebook(src,dest,digest,json.loads(pin.read_text()))
