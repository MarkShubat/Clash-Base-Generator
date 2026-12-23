"""python audit.py training/R13_multi_v1 hall_of_fame [first_episode_exclusive]"""
from pathlib import Path
from collections import Counter, defaultdict
import sys,json,hashlib,statistics
def identity(doc):
    doc=doc.get('project',doc)
    board=doc.get('board') or doc['boards'][0]
    items=[{k:i[k] for k in ('key','x','y','level','mode') if k in i} for i in board['items']]
    return hashlib.sha256(json.dumps(sorted(json.dumps(i,sort_keys=True) for i in items)).encode()).hexdigest()
def audit(root,hall,start):
    m=json.loads((root/'metrics.json').read_text())
    print(m['episodes'],m['start'],m['active'])
    for d in m['active']:
        names={identity(json.loads(f.read_text())):f.stem for f in sorted((hall/d).glob('*.json'))}
        groups=defaultdict(list)
        rows=json.loads((root/d/'pairs.json').read_text())
        for r in rows:
            if r['step']*16<start or r['source']!='human':continue
            name=names.get(r['board'],r.get('name','?'+r['board'][:12]))
            groups[name,r['mode'],r['style']].append(r)
        for key,g in sorted(groups.items()):
            wins=[r for r in g if r['score'][0]==3]
            print(*key,len(g),round(statistics.mean(r['score'][1] for r in g),2),max(r['score'][1] for r in g),sum(r['score'][0]>=2 for r in g),len(wins),[w.get('seed',w['step']) for w in wins])
if __name__=='__main__':audit(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]) if len(sys.argv)>3 else 0)
