"""Continue accepted #4 trials with adaptive third barrel and frozen starting coordinates."""
import sys
import json
from concurrent.futures import ProcessPoolExecutor
import brute as m

def route(row):
    at,x,y=row['bar']
    old=m.ORDERS
    m.ORDERS=sorted(m.orders_for({'4.at':at,'4.x':x,'4.y':y}),key=lambda a:a['at'])
    try:
        result=m.run((row['seed'],{},10,True))
    finally:
        m.ORDERS=old
    result['bar']=row['bar']
    result.pop('changes')
    return result

if __name__=='__main__':
    with open(sys.argv[1]) as f:
        jobs=[r for r in map(json.loads,f) if not r['rejected']]
    with ProcessPoolExecutor(int(sys.argv[2]),initializer=m.init) as pool:
        for row in pool.map(route,jobs):
            print(json.dumps(row),flush=True)
