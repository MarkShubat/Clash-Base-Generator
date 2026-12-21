"""Test the embedded Colab package in a fresh interpreter, isolated from repo rl."""
from pathlib import Path
import subprocess
import sys


def test_r11():
    subprocess.run([sys.executable, "-I", str(Path(__file__).resolve())], check=True)


if __name__ == "__main__":
    import ast,base64,collections,json,zlib,tempfile,random
    root=Path(__file__).resolve().parents[1]
    n=root/"notebooks"
    s=(n/'R11.py').read_text()
    assert s==''.join(''.join(c['source']) for c in json.loads((n/'R11.ipynb').read_text())['cells'])
    compile(s,'R11.py','exec')
    assert 'kaggle' not in s.lower() and 'r9pack.json' not in s
    assert "drive.mount('/content/drive')" in s
    p=json.loads(zlib.decompress(base64.b64decode(s.split("PAYLOAD='")[1].split("'")[0])))
    t=p['rl/train.py']
    assert p['rl/dashboard.py']==(root/'dashboard.py').read_text()
    if (root/'experiments/r11/train.py').exists():assert t==(root/'experiments/r11/train.py').read_text()
    compile(t,'train','exec')
    for node in ast.parse(t).body:
        if isinstance(node,ast.FunctionDef) and node.name in ('haste_rows','source_slot'):
            exec(ast.unparse(node))
    for style in ['policy','explore','archive','wild']:
        for first,second in [(True,False),(False,True),(True,True),(False,False)]:
            rec=dict(style=style,trace=[dict(recipe=dict(orders=[dict(card='Battle Ram')]+[dict(card='Endless Haste')]*int(h))) for h in [first,second]])
            assert haste_rows(rec,.05)==({1:.05} if first and style in ('policy','explore') else {})
            assert not haste_rows(rec,0)
    for block in range(10):
        assert collections.Counter(source_slot(i+20*block,j) for i in range(20) for j in range(8))==dict(champion=96,mutation=40,human=24)
    with tempfile.TemporaryDirectory() as tmp:
        for k,v in p.items():
            f=Path(tmp)/k
            assert f.resolve().is_relative_to(Path(tmp))
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_text(v)
        sys.path[:0]=[tmp,tmp+'/tools']
        from rl.terrain import IDS,ident,items,change,pack,valid,base
        for d in IDS:
            b=base(d)
            start=ident(b)
            def layout(seed):return pack(d,[dict(i) for i in items(b)],random.Random(seed))
            a=layout(710000)
            fresh=layout(810000+26592*16)
            assert valid(d,a) and valid(d,fresh) and ident(a)==ident(layout(710000))!=ident(fresh)
            assert valid(d,change(d,b,'mixed',9100000)) and ident(b)==start
    print('R11 checks passed')

    # Exercise both signatures without importing the PyTorch runtime.
    learn_node=next(n for n in ast.parse(t).body if isinstance(n,ast.FunctionDef) and n.name=='learn')
    exec(ast.unparse(learn_node))
    import inspect
    inspect.signature(learn).bind(None,None,[],None,[])
    inspect.signature(learn).bind(None,None,[],None,[],[])
    # Run actual sample preparation up to the first optimization loop.
    learn_node.body=learn_node.body[:next(i for i,n in enumerate(learn_node.body) if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='fresh')+1]
    exec(ast.unparse(learn_node)+'\n    return fresh')
    data=[((1,1,0),[1],0),((0,0,0),[2],0)]
    assert learn(None,None,data,None,[])==[([1],.5,{}),([2],-.5,{})]
    assert learn(None,None,data,None,[],[{0:.05},{}])==[([1],.5,{0:.05}),([2],-.5,{})]
    print('Both learn signatures passed')
