"""A0 geometry with single wall removal. No targeting model or attack results."""
from pathlib import Path
import json
import sys
import pandas as pd
import numpy as np
from pilot import mapdata,t,binary_propagation


def changes(board,s):
    start,walk,_ = mapdata(s)
    allowed = walk.copy()
    wall = np.zeros_like(allowed)
    for item in t.items(board):
        k = item['key']
        if k=='Wall':
            x,y = t.pos(item)
            wall[y,x] = True
        elif k!='Mega Tesla' and t.CAT[k]['kind']!='trap':
            x,y = t.pos(item)
            w,h = t.size(item)
            allowed[max(0,y-4):y+h+4,max(0,x-4):x+w+4] = False
    free = allowed & ~wall
    def zone():
        return binary_propagation(start,structure=np.ones((3,3)),mask=free)
    initial = zone().sum()
    result = {}
    for x,y in t.walls(board):
        free[y,x] = allowed[y,x]
        result[f'{x}/{y}'] = int(zone().sum()-initial)
        free[y,x] = False
    # Recover all ties for F with the same four-neighbor definition as A5.
    from scipy import ndimage
    from collections import Counter
    labels,_ = ndimage.label(walk & ~wall)
    outside = set(labels[start])
    counts = Counter(labels[i['y'],i['x']] for i in t.items(board)
                     if i['key']!='Wall' and t.CAT[i['key']]['kind']!='trap')
    gains = {}
    for x,y in t.walls(board):
        adj = {labels[j,i] for i,j in [(x-1,y),(x+1,y),(x,y-1),(x,y+1)]
               if 0<=i<50 and 0<=j<50} - {0}
        gains[f'{x}/{y}'] = sum(counts[g] for g in adj-outside) if adj & outside else 0
    return result,gains


if __name__=='__main__':
    root = Path(sys.argv[2])
    data = pd.read_csv(sys.argv[1])
    records = []
    for r in data.itertuples():
        board = json.loads((root/(r.name+'.json')).read_bytes())
        assert t.ident(board)[:12]==r.id
        gain,gains = changes(board,r.district)
        assert max(gains.values())==r.gain
        best = [gain[k] for k,v in gains.items() if v==r.gain and v>0]
        records.append(dict(name=r.name,kind=r.kind,F_gain=int(r.gain),
                            F_cell=r.breach,F_zone=gain.get(r.breach),
                            ties=len(best),max_at_F=max(best,default=None),max_zone=max(gain.values()),walls10=sum(v>=10 for v in gain.values())))
    pd.DataFrame(records).to_csv(sys.argv[3],index=False)
