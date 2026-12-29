"""python report_a5.py topo.jsonl"""
import sys
import json
import numpy as np

rows = [json.loads(line) for line in open(sys.argv[1])]
assert len(rows)==len({x['file'] for x in rows})==66
pairs = [(x,y) for x in rows for y in rows if x['district']==y['district']
         and '_tournament_' in x['file'] and '_internet_' in y['file']]
assert len(pairs)==48
for mode in ['four','eight']:
    for key in ['contact',*rows[0][mode]]:
        def val(row):
            return row['contact'] if key=='contact' else row[mode][key]
        d = np.round([val(x)-val(y) for x,y in pairs if val(x) is not None and val(y) is not None],8)
        print(mode,key,sum(d>0),sum(d==0),len(d))
for row in rows:
    print(row['file'],round(row['contact'],1),*(None if v is None else round(v,2)
           for v in row['eight'].values()))
