"""Compare replay, runtime map and district topology without modifying them."""
import json
from collections import Counter
import brute as m
m.init()
doc=m.BASE['board']
board=m.layout.engine_board(m.BASE)['board']
assert board['obstacles']==doc['obstacles']
assert [(i['x'],i['y']) for i in board['items']]==[(i['x'],i['y']) for i in doc['items']]
native=m.engine.serve.native_trial
req=m.engine.rules.attack.request_for(m.layout.engine_board(m.BASE),m.RECIPE,m.engine.cards,quiet=True)
level,placed,size,margin=native.layout(req,m.engine.cat,m.engine.serve.DATABASE)
assert size==50 and margin==0
assert [(o['data']-65000000,o['x'],o['y']) for o in level['obstacles']]==[(o['type'],o['x'],o['y']) for o in doc['obstacles']]
for b in level['buildings']:
    item=doc['items'][placed[b['id']][0]]
    assert (item['x'],item['y'])==(b['x'],b['y'])
cells=json.loads((m.HERE.parents[1]/'district_topologies/skeleton_park_topology.json').read_text())['map']['cells']
terrain={}
for o in board['obstacles']:
    art=m.engine.cat['terrainArt'][o['type']]
    for dx in range(art['w']):
        for dy in range(art['h']):
            pos=o['x']+dx,o['y']+dy
            assert pos not in terrain
            terrain[pos]=art['passable']
counts=Counter()
for y,row in enumerate(cells):
    for x,kind in enumerate(row):
        expected={'water':False,'mountain':False,'impassable_bush':False,'bridge':True}.get(kind)
        assert terrain.get((x,y))==expected,(x,y,kind)
        counts[kind]+=1
print(len(board['obstacles']),counts)
