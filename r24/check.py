"""Offline R24 release checks. Run after build.py, without a training session."""
from pathlib import Path
import time, sys, json, ast, tempfile, types, shutil, zipfile
sys.path.insert(0,'v/trainer')
from rl import raid22 as r
for i in range(101):
 for j in range(101):
  for s in range(3):
   a,b=r.targets([(s,i),(2,j)])
   assert (a>0)==(i>j) and (a==0)==(i==j) and a==-b
   assert r.targets([(3,100),(s,i)])==[.5,-.5]
assert r.targets([(3,100)]*2)==[0,0]
assert r.target((1,81),(2,69))>0
assert zipfile.ZipFile('r24.zip').testzip() is None
# Isolate actual source selection and version checks from Drive I/O.
src=Path('v/runner.py').read_text()
node=next(c for c in ast.parse(src).body if isinstance(c,ast.ClassDef) and c.name=='SafeStore')
fn=next(m for m in node.body if getattr(m,'name','')=='restore')
import textwrap
snippet=textwrap.dedent('\n'.join(src.splitlines()[fn.lineno-1:fn.end_lineno])).split('    self.resources(root)')[0]
TARGET22='R24_multi_v1'
MINUTES=600
def validate(tmp,d):return json.loads(tmp.read_text())['episodes']
exec(snippet)
class Fake:
 districts=[]
 def folder(self,p,n,*a):return n
 def listing(self,p,*a):return self.files[p]
 def download(self,item,path):path.write_text(json.dumps(item))
def run(at,best,resume=False):
 with tempfile.TemporaryDirectory() as d:
  f=Fake()
  f.base=f.run=Path(d)
  f.files={'notebooks':{'R24.ipynb':{'id':'b'}},TARGET22:{},'R23_1_multi_v1':{'metrics.json':dict(control22=dict(at=at),best22=dict(at=best)),'best.pt':dict(episodes=best,objective='paired22',best22=dict(at=best))}}
  if resume:f.files[TARGET22]['latest.pt']=dict(episodes=113008,objective='paired24',r24Origin=best)
  restore(f)
  assert f.start==(113008 if resume else best)
  assert f.source==(TARGET22 if resume else 'R23_1_multi_v1')
if __name__=='__main__':
 sys.modules['torch']=types.SimpleNamespace(load=lambda path,**kw:json.loads(path.read_text()))
 for best in (102480,106576):
  run(106576,best)
  run(106576,best,True)
 try:run(102480,102480)
 except ValueError as e:assert '106576' in str(e)
 else:raise AssertionError('early import')
 print('R24 OK')
# Check the PPO fixture against the exact expected expression even without Torch.
from math import tanh
fixture=Path('v/trainer/tests/rl/test_r15.py').read_text()
block=fixture[fixture.index('        delta = '):fixture.index('        actual = sorted')]
exec(textwrap.dedent(block))
assert r.targets([(3,100,0),(3,100,50),(2,99,10),(1,40,0)])==[0,0,reward,-reward]
print('PPO targets',reward)
