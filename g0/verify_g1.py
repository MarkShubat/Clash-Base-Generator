"""Independent static checks on fixed regions. Outputs private metrics."""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.spatial.distance import cdist

from check_b36 import Board, catalog
from check_b4 import terrain
from pilot_g1 import metrics, score


def unseen(card,cat):
    b = Board(card,cat)
    _,walk,_ = terrain(card['district'])
    built = np.zeros_like(walk)
    free = walk.copy()
    for k,x,y,*_ in card['items']:
        if k=='Wall':
            free[y,x] = False
        elif not k.endswith('Trap') and k not in ('Mine','Mega Mine'):
            s = cat[0][k]
            built[y:y+s,x:x+s] = True
    radius = distance_transform_edt(~built)
    result = []
    for mode,mask in enumerate([free & ~built,np.ones_like(free)]):
        def fire(region):
            points = np.argwhere(region)[:,::-1]+.5
            ds = cdist(points,b.xy[:len(b.idx)])
            return ((ds>=b.lo)&(ds<=b.hi)&b.modes[mode]).astype(np.int32)
        a = fire(mask & (radius<=2))
        n = a.sum(1)
        single = a[n==1].sum(0)
        double = a[n==2]
        lost = double.T@double + single[:,None] + single[None,:]
        np.fill_diagonal(lost,0)
        worst = ((n==0).sum()+lost.max())/len(a)
        outer = fire(mask & (radius>2) & (radius<=6))
        result.append([100*worst,100*np.mean(outer.sum(1)==0)])
    return np.array(result)


def main(deck,table,freeze,output):
    cat = catalog(table)
    cards = {k[:12]:v for k,v in json.loads(Path(deck).read_bytes())['cards'].items()}
    weights = json.loads(next(l[7:] for l in Path(freeze).read_text().splitlines() if l.startswith('frozen ')))
    rows = list(map(json.loads,Path(output).read_text().splitlines()))
    assert len(rows)==len({r['id'] for r in rows})==16
    checks = []
    for r in rows:
        orig,new = cards[r['id']],r['candidate']
        np.testing.assert_allclose(score(new,cat,weights)-score(orig,cat,weights),r['gain'],atol=1e-8)
        for c,k in [(orig,'baseline'),(new,'after')]:
            np.testing.assert_array_equal(metrics(c,cat,Board(c,cat)),r[k])
        values = np.array([unseen(c,cat) for c in (orig,new)])
        print(r['name'],np.round(values[1]-values[0],2).flatten())
        checks.append(values)
    x = np.array(checks)
    print('before/after',x.mean(0),'worse',(x[:,1]>x[:,0]).sum(0))
    for k in ('baseline','after'):
        values = np.array([r[k] for r in rows])
        print(k,(values[:,:,:4]/values[:,:,4:]).mean(0)*100)


if __name__=='__main__':
    main(*sys.argv[1:])
