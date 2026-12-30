"""Verify endpoints and produce a private 24-pair review deck."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from check_b36 import Board, catalog, prepare
from check_b33 import geometry
from check_b34 import profile


def report(deck,table,freeze,results,output):
    df,boards,scores,coeff,actual = prepare(deck,table,freeze)
    cat = catalog(table)
    rows = {r['id']:r for r in map(json.loads,Path(results).read_text().splitlines())}
    assert set(rows)==set(df.id[df.split=='train'])
    sources = {row.id:i for i,row in df.iterrows() if row.split=='train'}
    modes = ['random','mean','stress','guard']
    def signature(card):
        return Counter((k,level,mode) for k,x,y,level,mode in card['items'])
    def slots(card):
        return Counter((cat[0][k],x,y) for k,x,y,*_ in card['items'])
    for ident,i in sources.items():
        b = boards[i]
        grid = np.array(json.loads(Path('district_topologies',b.card['district']+'_topology.json').read_bytes())['map']['cells'])
        orig = profile(b.card['items'],grid)
        for mode in modes:
            v = rows[ident][mode]
            u = np.array(v['u'])
            b.evaluate(u[None])
            card = b.materialize(u)
            assert signature(card)==signature(b.card) and slots(card)==slots(b.card)
            other = Board(card,cat)
            delta = other.evaluate(other.orig[None])[0]-actual[i]
            np.testing.assert_allclose(delta,v['delta'],atol=1e-8)
            np.testing.assert_allclose(coeff@delta,v['gain'],atol=1e-8)
            np.testing.assert_allclose(delta[4:]+actual[i,4:],geometry(card['items'])[3:],atol=1e-8)
            for l,r in zip(orig,profile(card['items'],grid)):
                np.testing.assert_allclose(l,r,atol=1e-8)
    for mode in modes:
        gain = np.array([r[mode]['gain'] for r in rows.values()])
        air = np.array([r[mode]['gap']-r['initial'] for r in rows.values()])
        land = np.array([r[mode]['land']-r['ground'] for r in rows.values()])
        if mode=='guard':
            assert max(air.max(),land.max())<=0
        print(mode,'mean gain median',np.median(gain.mean(1)),'all positive',(gain.min(1)>0).sum(),
              'all above .25',(gain.min(1)>.25).sum(),'air/land medians',np.median(air),np.median(land),
              'worse air/land',(air>0).sum(),(land>0).sum(),'over 5pp',(air>5).sum(),(land>5).sum(),
              'stress test',((gain.min(1)>.25)&(air>5)).sum(),((gain.min(1)>.25)&(air>10)).sum())
    rng = np.random.default_rng(3601)
    queue = []
    # Exclude published examples from the review panel.
    for district in sorted(set(df.district)):
        pool = [k for k,i in sources.items() if df.district[i]==district and
                df.name[i] not in {'goblin_mines_default','golem_quarry_internet_01','skeleton_park_internet_01'}]
        rng.shuffle(pool)
        for mode,key in zip(('mean','guard','stress'),pool):
            queue.append((key,mode))
    rng.shuffle(queue)
    cards,pairs = {},[]
    def add(card):
        card = dict(card,items=sorted(card['items'],key=lambda r:(r[2],r[1],r[0])))
        uid = hashlib.sha256(json.dumps(card,separators=(',',':')).encode()).hexdigest()
        assert uid not in cards
        cards[uid] = card
        return uid
    for key,mode in queue:
        b = boards[sources[key]]
        new = b.materialize(np.array(rows[key][mode]['u']))
        left,right = add(b.card),add(new)
        if rng.integers(2):
            left,right = right,left
        pairs.append(dict(id=len(pairs)+1,left=left,right=right,group='control',repeatOf=None))
    assert len(pairs)==24 and len(cards)==48
    bundle = dict(format='G0.deck.1',version='G0-B36-01',cards=cards,pairs=pairs)
    with open(output,'x') as fh:
        json.dump(bundle,fh,separators=(',',':'))


if __name__=='__main__':
    report(*sys.argv[1:])
