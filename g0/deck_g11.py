"""Private editor deck. Derive answer side by matching originals to B3."""
import hashlib
import json
import random
import sys
from pathlib import Path


def main(deck,results,out,archive):
    if archive != "--reproduce-b3":
        from check_sources import check
        check(deck,results,archive)
    cards = {k[:12]:c for k,c in json.loads(Path(deck).read_bytes())['cards'].items()}
    rows = list(map(json.loads,Path(results).read_text().splitlines()))
    assert len(rows)==16
    rng = random.Random(1157)
    rng.shuffle(rows)
    sides = [True,False]*8
    rng.shuffle(sides)
    pairs,items = [],{}
    for i,(r,flip) in enumerate(zip(rows,sides),1):
        ids = []
        for c in (cards[r['id']],r['flex']['candidate']):
            obj = dict(district=c['district'],items=sorted(c['items'],key=lambda row:(row[2],row[1])))
            uid = hashlib.sha256(json.dumps(obj,separators=(',',':')).encode()).hexdigest()
            assert uid not in items
            items[uid] = obj
            ids.append(uid)
        if flip:
            ids.reverse()
        pairs.append(dict(id=i,left=ids[0],right=ids[1],group='control',repeatOf=None))
    digest = hashlib.sha256(json.dumps(pairs).encode()).hexdigest()[:12]
    with open(out,'x') as f:
        json.dump(dict(format='G0.deck.1',version='G11-'+digest,cards=items,pairs=pairs),f,separators=(',',':'))


if __name__=='__main__':
    main(*sys.argv[1:])
