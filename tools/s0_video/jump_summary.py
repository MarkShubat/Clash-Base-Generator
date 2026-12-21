"""Summarize jump_path.py output and build a retry grid from rejected barrels."""
import sys,json
from pathlib import Path

if len(sys.argv)>1:
    with Path(sys.argv[1]).open() as f:
        next(f)
        trials=[json.loads(line) for line in f]
    print(json.dumps([{k:[v] for k,v in a['changes'].items()}
                      for a in trials if a.get('index')==9]))
else:
    print('x,y,at,log55,spear_target,spear_x,spear_y,spear_fall,first_new_target,time,x,y,hp')
    for line in sys.stdin:
        r=json.loads(line)
        def one(seq):
            return next(iter(seq),[None]*8)
        def sec(e):
            return round(e[0]*.016,3) if e[0] is not None else ''
        events=r['events']
        c=r['jump']
        log=one(e for e in events if e[5])
        spear=one(e for e in events if e[1]==56)
        fall=one(e for e in events if not e[7])
        after=one(e for e in events if not e[7] and e[1] not in (-1,56))
        print(c.get('6.x',37.2),c.get('6.y',23.1),c.get('6.at',84),
              sec(log),sec(spear),*spear[2:4],sec(fall),after[1],sec(after),*after[2:5],sep=',')
