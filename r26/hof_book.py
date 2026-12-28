import json,sys,hashlib
from pathlib import Path
def build(book,archive,release,dest):
    nb=json.loads(book.read_text())
    pins={'RELEASE':release,'SHA256':hashlib.sha256(archive.read_bytes()).hexdigest()}
    for i,c in enumerate(nb['cells']):
        c.update(outputs=[],execution_count=None,metadata={})
        lines=c['source']
        if i==0:lines[0]='# R26 HOF · продолжение R26 latest.pt · не запускать параллельно с R26.\n'
        for j,line in enumerate(lines):
            key=line.split('=',1)[0]
            if key in pins:lines[j]=key+'='+repr(pins.pop(key))+'\n'
        compile(''.join(lines),'cell','exec')
    if pins:raise ValueError(pins)
    nb['metadata']={'kernelspec':{'name':'python3','display_name':'Python 3'},'accelerator':'GPU'}
    dest.write_text(json.dumps(nb,ensure_ascii=False,indent=1))
if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],Path(sys.argv[4]))
