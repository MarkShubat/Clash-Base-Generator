"""python r18/build.py notebooks/R17.ipynb notebooks/R18.ipynb"""
import base64, json, sys, zlib
from pathlib import Path

here = Path(__file__).resolve().parent
nb = json.loads(Path(sys.argv[1]).read_text())
cfg, runner = nb['cells']
payload, = [line for line in runner['source'] if line.startswith('PAYLOAD=')]
data = json.loads(zlib.decompress(base64.b64decode(payload.split("'")[1])))
data['rl/waves.py'] = (here / 'waves.py').read_text()


def edit(old, new):
    global s
    if s.count(old) != 1:
        raise ValueError(old)
    s = s.replace(old, new)


def span(start, end, new):
    i = s.index(start)
    edit(s[i:s.index(end, i)], new)


s = data['rl/train.py']
edit('from rl.transfer import Transfer', 'from rl.transfer import Transfer\nfrom rl import waves as w18')
span('def required(', 'def family_key', '')
edit('previous=[]', 'first_met=False\n            constrained=[]')
edit('card,need=required(style,phase,previous)', '''task=w18.constraint(style,phase,first_met,seed)
                if task:constrained.append(phase+1)''')
span('                        if TRANSFER:free_mask=', '                        if preset:', '''                        if phase:legal[names.index(w18.HASTE)]=False
                        if TRANSFER:free_mask=np.append(legal,False)
                        w18.restrict(legal,task,names,counts,cfg['spells'],kind,air_mask,
                                     cost,left[kind],cfg['troop_spaces'])
                        if style=='zero':legal[miner]=False
''')
edit("previous=[o['card'] for o in orders]", """met=w18.matches(style,[o['card'] for o in orders],costs,raid.AIR,cfg['troop_spaces'])
                if task and not met:raise ValueError(('unmet',style,phase))
                if not phase:first_met=met""")
edit('trace=trace,mode=mode,style=style,reactions=', 'trace=trace,mode=mode,style=style,constrained=constrained,reactions=')
edit("row['carry']=len", """row['constrained']=rec['constrained']
            row['taskWaves']=[i+1 for i,w in enumerate(waves) if w18.matches(style,w,costs,raid.AIR,cfg['troop_spaces'])]
            row['carry']=len""")
edit("elite=d['elites'][m]", "elite={k:v for k,v in d['elites'][m].items() if all(w18.HASTE not in w for w in v['waves'][1:])}")
edit("elite=d['elites'][mode]", """elite={k:v for k,v in d['elites'][mode].items()
                       if all(w18.HASTE not in w for w in v['waves'][1:])}""")
# Keep full recurrent context. Give the successful specialist army its
# own mean so the other wave cannot dilute its recruitment gradient.
edit("if army_choices.any():loss=loss-.04*lp[good][army_choices].mean()", """if army_choices.any():
                    focus=torch.as_tensor(getattr(rehearse,'focus',[]),device=sp.device)
                    if focus.numel() and focus.any():
                        loss=loss-.01*lp[good][army_choices].mean()-.03*lp[good][focus.bool()].mean()
                    else:loss=loss-.04*lp[good][army_choices].mean()""")
edit('specialReplays=getattr', 'replayStyles=dict(getattr(memory,"styles",{})),specialReplays=getattr')
edit('R17 requires', 'R18 requires')
data['rl/train.py'] = s
s = data['rl/transfer.py']
edit('class Transfer:', '''from collections import Counter

class Demo(list):
    pass

class Transfer:''')
edit('self.pool=OrderedDict()', 'self.pool=OrderedDict()\n        self.styles=Counter()')
edit('demo=[]', """special=r['style']!='policy'
        phases=r.get('taskWaves',[])
        if special and not phases:return
        demo=Demo()
        demo.focus=[]""")
edit('demo.append(', """demo.focus.append(bool(special and row[1][-1] and int(row[1][-5])+1 in phases))
            demo.append(""")
edit('self.pool[key]=(demo,8)', 'self.pool[key]=(demo,8 if special else 4)')
edit('            self.pool.popitem(last=False)', """            del self.pool[next((k for k in self.pool if k[-1]=='policy'),next(iter(self.pool)))]""")
edit('key,(rows,n)=self.pool.popitem(last=False)', """want_special=self.count%2==0
        key=next((k for k in self.pool if (k[-1]!='policy')==want_special),next(iter(self.pool)))
        rows,n=self.pool.pop(key)
        self.styles[key[-1]]+=1""")
data['rl/transfer.py'] = s
for test in ('tests/rl/test_r12.py','tests/rl/test_schedule15.py'):
    s=data[test].replace('source_slot,required','source_slot').replace('required,source_slot','source_slot')
    s='from rl.waves import constraint, matches\n'+s
    if 'r12' in test:
        edit("required('air',0,[]),(None,0)", "constraint('air',0,False,3),None")
        edit("required('golem',0,[]),('Mountain Golem',1)", "constraint('golem',0,False,2),'golem'")
        edit("required('policy',0,[]),(None,0)", "constraint('policy',0,False,2),None")
    else:
        edit("required('carts',1,['Siege Cart Squad']),('Siege Cart Squad',1)", "matches('carts',['Siege Cart Squad'],{},set(),250),False")
        edit("required('inferno',0,[]),('InfernoDragon',1)", "constraint('inferno',1,False,3),'inferno'")
    data[test]=s
data['tests/rl/test_waves.py']=(here/'test_waves.py').read_text()
for path in ('rl/train.py','rl/transfer.py','rl/waves.py'):
    compile(data[path], path, 'exec')

s = ''.join(cfg['source'])
span('# R17', 'import os', '''# R18 · 2048 новых эпизодов. Контроль A уже посчитан в R17.
REFERENCE_RUN='20261225-035935'
EPISODES_PER_ARM=2048
''')
cfg['source'] = s.splitlines(True)
s = ''.join(runner['source']).replace(payload,'PAYLOAD_PLACEHOLDER\n')
edit("experiment=base/'training'/'R17_AB'/", """reference=base/'training'/'R17_AB'/REFERENCE_RUN
baseline=json.loads((reference/'comparison.json').read_text())['A']
assert baseline['variant']=='R15.3' and baseline['end']-baseline['start']==EPISODES_PER_ARM
assert DISTRICTS==ALL_DISTRICTS
experiment=base/'training'/'R18'/""")
edit("base/'training/R15_multi_v1/latest.pt'", "reference/'input.pt'")
edit("base/'hall_of_fame'", "reference/'hall_of_fame'")
edit("scores={}","""scores={'A':baseline,'reference':REFERENCE_RUN}
def folder(label):
    return (reference if label=='A' else experiment)/label/'R15_bench'""")
edit("for label in ('B','A'):", "for label in ('B',):")
edit("experiment/label/'R15_bench'/'metrics.json'", "folder(label)/'metrics.json'")
edit("root=experiment/label/'R15_bench'", "root=folder(label)")
edit("'R17-AB-'", "'R18-'")
s=s.replace("'R17' if label=='B' else 'R15.3'", "'R18'")
edit("print('R15',label", "print('R18',label")
s=s.replace("stage('R15 ·", "stage('R18 ·")
edit("    print(label,info['humanPolicy']", """    info['freeWaves']={name:{pos:sum(r['events'][name]==pos for r in recent)
                       for pos in ('1','2','12')} for name in ('sparky','golem','haste','air','freeze','carts')}
    if label=='B':
        rows=[r for district in DISTRICTS for r in json.loads((root/district/'pairs.json').read_text())
              if r.get('runStart')==info['start']]
        assert len(rows)==EPISODES_PER_ARM
        assert not any('Endless Haste' in w for r in rows for w in r['cards'][1:])
        assert all(r['taskWaves'] or len(r['cards'])==1 for r in rows if r['style']!='policy')
        info['taskWaves']={style:{pos:sum(''.join(map(str,r['taskWaves']))==pos for r in rows if r['style']==style)
                           for pos in ('1','2','12','')} for style in sorted({r['style'] for r in rows}-{'policy'})}
    print(label,info['humanPolicy']""")
edit('PAYLOAD_PLACEHOLDER', "PAYLOAD='"+base64.b64encode(zlib.compress(json.dumps(data).encode(),9)).decode()+"'")
runner['source']=s.splitlines(True)
for cell in nb['cells']:
    cell['outputs']=[]
    cell['execution_count']=None
    compile(''.join(cell['source']),'cell','exec')
Path(sys.argv[2]).write_text(json.dumps(nb,ensure_ascii=False))
