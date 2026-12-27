"""python r25/book.py RELEASE_ID LEASE_ID   (from repository root)"""
from pathlib import Path
import hashlib
import json
import re
import sys

book = json.loads(Path('notebooks/R24.ipynb').read_text())
release, lease = sys.argv[1:]
pins = dict(RELEASE=release, LEASE=lease, SHA256=hashlib.sha256(Path('r25.zip').read_bytes()).hexdigest())
for i, cell in enumerate(book['cells']):
    cell.update(metadata={}, outputs=[], execution_count=None)
    source = ''.join(cell['source']).replace('R24','R25')
    if i == 0:
        source = '# R25 · Первый запуск из последнего сохранения R24. Далее своё сохранение.\n'+source.split('\n',1)[1]
    else:
        for key,value in pins.items():
            source,n = re.subn('^'+key+'=.*',key+'='+repr(value),source,flags=re.M)
            assert n == 1
    compile(source,'cell','exec')
    cell['source'] = source.splitlines(True)
Path('notebooks/R25.ipynb').write_text(json.dumps(book,ensure_ascii=False,indent=1)+'\n')
