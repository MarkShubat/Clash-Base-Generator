"""Read R27.6 release, check training catalog and reconcile with pilot."""
import json
from pathlib import Path
from pilot import t


def pool(pilot, hof):
    old = {p.stem:json.loads(p.read_bytes()) for p in Path(pilot).glob('*.json')}
    ids = {t.ident(b) for b in old.values()}
    assert len(ids)==len(old)==66
    out = {}
    for s,(train,val,boards) in json.loads(Path(hof).read_bytes()).items():
        assert not train.keys() & val.keys() and train.keys()|val.keys()==boards.keys()
        for bid,b in boards.items():
            name = (train|val)[bid]['name']
            assert t.valid(s,b) and t.ident(b)==bid and name not in out
            out[name]=(s,b,bid,'validation' if bid in val else 'train',
                       'pilot' if bid in ids else 'revision' if name in old else 'new')
    assert len({v[2] for v in out.values()})==len(out)==110
    assert set(old)<=out.keys()
    return out


if __name__=='__main__':
    import sys
    from collections import Counter
    out = pool(*sys.argv[1:3])
    target = Path(sys.argv[3])
    target.mkdir(exist_ok=False)
    for name,(_,b,bid,split,status) in out.items():
        (target/(name+'.json')).write_text(json.dumps(b))
        if status=='revision':
            print(name,bid[:12])
    print(Counter(v[4] for v in out.values()))
