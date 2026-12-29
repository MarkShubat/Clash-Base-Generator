"""python answers_b3.py G0-110.json G0-answers-N.jsonl > active.jsonl"""
import json
import sys
from pathlib import Path

def read(deck,path):
    header,*events = [json.loads(s) for s in Path(path).read_text(encoding='utf-8-sig').splitlines() if s.strip()]
    if header['format']!='G0.answers.1' or header['version']!=deck['version']:
        raise ValueError('Unexpected deck or journal')
    stack = []
    for e in events:
        if 'undo' in e:
            if not stack or stack.pop()['id']!=e['undo']:
                raise ValueError('Unexpected undo')
            continue
        pair = deck['pairs'][len(stack)]
        if any(e[k]!=v for k,v in pair.items()):
            raise ValueError('Pair mismatch')
        a,b = sorted((e['left'],e['right']))
        value = dict(left=2,leanLeft=1,tie=0,leanRight=-1,right=-2,skip=None)[e['vote']]
        if value is not None and a!=e['left']:
            value=-value
        role = dict(control='holdout',repeat='repeat').get(pair['group'],'train')
        stack.append(dict(e,a=a,b=b,preference=value,role=role,session=header['session']))
    if len(stack)!=header['answered']:
        raise ValueError('Incomplete journal')
    return stack

if __name__=='__main__':
    for row in read(json.loads(Path(sys.argv[1]).read_bytes()),sys.argv[2]):
        print(json.dumps(row))
