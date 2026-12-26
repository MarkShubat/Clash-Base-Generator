"""Build R22 from the unchanged R21.4.1 ZIP and its compact launch book."""
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
LEASE = runpy.run_path(str(HERE.parent/'r21/lease5/build.py'))


def build(src, dest):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        archive = base / 'base.zip'
        LEASE['build'](src, archive)
        with zipfile.ZipFile(archive) as z:
            z.extractall(base)
            names = set(z.namelist())
        subprocess.run(['git', 'apply', '--no-index', '--whitespace=error',
                        str(HERE/'release.patch')], cwd=base, check=True)
        extras = {'trainer/rl/raid22.py':'raid22.py',
                  'trainer/tests/rl/test_r22.py':'test_r22.py'}
        with zipfile.ZipFile(dest,'w') as out:
            for name in sorted(names | set(extras)):
                raw = (HERE/extras[name] if name in extras else base/name).read_bytes()
                if name.endswith('.py'):
                    compile(raw, name, 'exec')
                out.writestr(zipfile.ZipInfo(name),raw,compress_type=zipfile.ZIP_DEFLATED)
    return hashlib.sha256(dest.read_bytes()).hexdigest()


def notebook(source, dest, digest, release='RELEASE_ID', lock='LEASE_ID',
             file_id='CHECKPOINT_ID', revision='REVISION_ID'):
    nb = json.loads(source.read_bytes())
    config, code = nb['cells']
    rows = ''.join(config['source']).replace('R21.4.1','R22').replace('R21','R22')
    rows = re.sub(r'\[(\d+), \d+, \d+\]',r'[\1, \1, \1]',rows)
    rows = rows.replace('if n<0:', 'if n<13:').replace('сумма {100-n}%','сумма {100-n}%, максимум 87%')
    rows = '# R22 · 10 часов на CPU. Сохранения в training/R22_multi_v1.\n'+rows
    body = ''.join(code['source'])
    if LEASE['BASE'] not in body or body.count('book_id=') != 1:
        raise ValueError('Expected R21.4.1 launch book')
    body = (f'RELEASE={release!r}\nSHA256={digest!r}\nLEASE={lock!r}\n'
            f'START_FILE={file_id!r}\nSTART_REVISION={revision!r}\n'+body.split('\n',3)[3])
    body = re.sub(r"book_id='[^']+'", 'start_file=START_FILE,start_revision=START_REVISION',body)
    assert 'book_id=' not in body
    body = body.replace('R21','R22')
    for cell, content in zip(nb['cells'],[rows,body]):
        compile(content,'launch','exec')
        cell.update(source=content.splitlines(True),outputs=[],metadata={},execution_count=None)
    nb['metadata']={'kernelspec':{'name':'python3','display_name':'Python 3'}}
    dest.write_text(json.dumps(nb,ensure_ascii=False,indent=1)+'\n')


if __name__=='__main__':
    source, out, *args = sys.argv[1:]
    digest = build(Path(source),Path(out))
    print(digest)
    if args:
        template, target, *ids = args
        notebook(Path(template),Path(target),digest,*ids)
