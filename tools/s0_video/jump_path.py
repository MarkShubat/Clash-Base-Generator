"""Track Sparky and the first Jump in fixed video openings, seed 300038."""
import json
from concurrent.futures import ProcessPoolExecutor
import brute as m

def measure(case):
    orders=m.orders_for(case)
    result={'jump':case,'events':[],'rejected':[]}
    native=m.engine.serve.native_trial.native_tick
    with m.engine.session(m.BASE,m.RECIPE,300038) as b:
        b.worker.delta=True
        prev=None
        def record():
            nonlocal prev
            actor=next((a for a in b.snapshot['actorFrame'][1] if a[1]==76000032),None)
            if not actor:
                return
            v=next(a for a in b.snapshot['actorVisualFrame'][1] if a[0]==actor[0])
            target=b.placed.get(v[5],(-1,))[0]
            state=(target,55 in b.spent, bool(b.hp.get(51)),bool(b.hp.get(56)))
            if state!=prev or b.tick%25==0:
                result['events'].append([b.tick,target,*[round(x/512-b.margin,3) for x in actor[2:4]],actor[4]/100,*map(int,state[1:])])
            prev=state
        for i,a in enumerate(orders,1):
            limit=min(native(a['at']),native(1110))
            while b.tick<limit and not b.done:
                b.step(min(limit,b.tick+(1 if b.tick>=2250 else 20)),borrow=True)
                record()
            if b.done or b.tick>=native(1110):
                break
            if b.try_drop(m.Drop(a['card'],a['x'],a['y'])) is None:
                result['rejected'].append(i)
            record()
    return result

if __name__=='__main__':
    cases=[{}, {'6.x':37.5,'6.y':23.1}, {'6.x':35,'6.y':22.8},
           {'6.x':38.4,'6.y':21.4},{'6.x':0,'6.y':0},{'6.at':112}]
    with ProcessPoolExecutor(4,initializer=m.init) as pool:
        for r in pool.map(measure,cases):
            print(json.dumps(r,separators=(',',':')),flush=True)
