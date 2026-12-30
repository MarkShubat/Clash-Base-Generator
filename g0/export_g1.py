"""Write generated JSONs using only verified original templates, plus blind comparison data."""
import csv
import hashlib
import io
import json
import random
import sys
import zipfile
from pathlib import Path
from check_b4 import signature, terrain


def from_board(board):
    return [[r['key'],r['x'],r['y'],r['level'],r.get('mode')] for r in board['items']]


def export(deck,hof,results,folder):
    path = Path(folder)
    path.mkdir(exist_ok=False)
    rows = list(map(json.loads,Path(results).read_text().splitlines()))
    cards = {k[:12]:c for k,c in json.loads(Path(deck).read_text())['cards'].items()}
    rng = random.Random(260108)
    rng.shuffle(rows)
    sides = [0,1]*8
    rng.shuffle(sides)
    panel = []
    grids = {}
    summary = io.StringIO()
    writer = csv.writer(summary)
    writer.writerow(['pair','file','new_side','changed','pairs_gain','mixed_front_gain',
                     'groups_shares_gain']+[f'{s}_{m}_{k}' for s in ('orig','new')
                     for m in ('ground','air') for k in ('open','thin','worst_one','largest','area')])
    with zipfile.ZipFile(hof) as src, zipfile.ZipFile(path/'G1-layouts.zip','x',zipfile.ZIP_DEFLATED) as out:
        for j,(r,side) in enumerate(zip(rows,sides),1):
            name = r['name']
            origin,candidate = cards[r['id']],r['candidate']
            district = origin['district']
            files = [p for p in src.namelist() if p.endswith('/'+name+'.json') and '/archive/' not in p]
            assert len(files)==1
            doc = json.loads(src.read(files[0]))
            board = doc['board']
            assert signature({'items':from_board(board)})==signature(origin)
            new_positions = {tuple(a[1:3]):b[1:3] for a,b in zip(origin['items'],candidate['items'])}
            for item in board['items']:
                item['x'],item['y'] = new_positions[item['x'],item['y']]
            assert signature({'items':from_board(board)})==signature(candidate)
            file = f'{district}/G1_{name}.json'
            out.writestr(file,json.dumps(doc,separators=(',',':')))
            writer.writerow([j,file,'AB'[side],r['changed'],*r['gain'],
                             *[v for key in ('baseline','after') for a in r[key] for v in a]])
            layouts = [origin,candidate]
            if side==0:
                layouts.reverse()
            grids[district] = terrain(district)[0].tolist()
            panel.append([district,*[sorted(c['items'],key=lambda a:(a[2],a[1])) for c in layouts]])
        out.writestr('G1-key.csv',summary.getvalue().encode('utf-8-sig'))
    code = hashlib.sha256(json.dumps(panel).encode()).hexdigest()[:12]
    (path/'panel.json').write_text(json.dumps(dict(pairs=panel,grids=grids,code=code),separators=(',',':')))


if __name__=='__main__':
    export(*sys.argv[1:])
