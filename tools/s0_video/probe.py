import brute as m
import json

def capture():
    e=m.engine
    with e.session(m.BASE,m.RECIPE,300038) as b:
        b.worker.delta=True
        for a in m.ORDERS:
            tick=e.serve.native_trial.native_tick(a['at'])
            if tick>=3108:break
            if tick>b.tick:b.step(tick,borrow=True)
            assert b.try_drop(m.Drop(a['card'],a['x'],a['y'])) is not None
        b.step(3108,borrow=True)
        assert any(v[1]==76000032 and v[2:4]==[16057,12194] for v in b.snapshot["actorFrame"][1])
        assert any(b.placed.get(v[5],[-1])[0]==136 for v in b.snapshot["actorVisualFrame"][1])
        return dict(remaining=e.rules.district_remaining(e.cat['modes']['capital'],b.request['board']['items'],b.hp,b.spent,None),carry=e.rules.carried_spells({'orders':m.ORDERS[:11]},e.cards,e.library))

def probe(state,x,y):
    with m.engine.session(m.BASE,m.RECIPE,300038,state=state) as b:
        b.worker.delta=True
        if b.pending:b.step(len(b.pending),borrow=True)
        if b.try_drop(m.Drop('Mega Sparky',x-.5,y-.5)) is None:return 'blocked'
        for _ in range(100):
            for a in b.snapshot['actorFrame'][1]:
                if a[1]==76000032:
                    v=next(v for v in b.snapshot['actorVisualFrame'][1] if v[0]==a[0])
                    if v[5]!=-1:
                        return b.placed.get(v[5],[-1])[0],a[2]/512,a[3]/512,b.tick
            b.step(b.tick+1,borrow=True)
from concurrent.futures import ProcessPoolExecutor
import sys

def prepare(column):
    global state
    m.init()
    state=capture()
    assert probe(state,16057/512,12194/512)=='blocked'
    state['remaining'][0]=0
    terrain=m.layout.district_obstacles('SkeletonParkDistrict')
    # The diagnostic worker only, after capturing the original board.
    m.layout.district_obstacles=lambda d:[o for o in terrain if not (
        o['x']==column and 23<=o['y']<=28)]

def point(pair):
    x,y=pair
    v=probe(state,x,y)
    if not v or v=='blocked':return [x,y,None,None,None,None]
    return [x,y,*v]

if __name__=='__main__':
    column=int(sys.argv[1])
    assert column in (35,36,37,38)
    points=[(16057/512,12194/512)]+[(x/10,y/10) for x in range(290,341,2) for y in range(210,251,2)]
    if len(sys.argv)>2:points=json.load(open(sys.argv[2]))
    with ProcessPoolExecutor(5,initializer=prepare,initargs=(column,)) as pool:
        for row in pool.map(point,points):
            print(json.dumps(row),flush=True)
