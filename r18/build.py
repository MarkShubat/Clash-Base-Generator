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

s=data['rl/train.py']
span("    if path.name not in", "    net=Policy(n).to(device)", """    if path.name!='R18_multi_v1' or not cp.is_file():
        raise ValueError('R18 requires its own initialized checkpoint')
    if not TRANSFER or lab.LEARN or lab.SYSTEM or not perf.FAST or perf.EPOCHS!=2 or perf.NEXT:
        raise ValueError('Expected R18 timed training with transfer')
    probe_count=0
""")
span('    source=cp if','    if source.is_file():','    source=cp\n')
edit("TRANSFER=os.getenv('R17_TRANSFER','0')=='1'", "TRANSFER=True")
edit("dict(version=15,objective=", "dict(version=18,objective=")
edit("info=dict(start=last*B", "info=dict(variant='R18',start=last*B")
edit("            if probe_count:return step-last<probe_count\n","")
edit("            if probe_count:checked=step-last==probe_count\n","")
s=s.replace("print('R15 ·","print('R18 ·").replace("print('R15 perf", "print('R18 perf")
data['rl/train.py']=s
compile(s,'rl/train.py','exec')
s=''.join(cfg['source'])
span('# R17','import os','# R18 · один запуск на 10 часов. Повторный запуск продолжает R18.\n')
span('MINUTES=1 ', 'FINAL=False', 'MINUTES=600\n')
span('COMPARE_ONLY=False','SPECIAL=', '')
s=s[:s.index('assert type(EPISODES_PER_ARM)')]
cfg['source']=s.splitlines(True)
s=''.join(runner['source']).replace(payload,'PAYLOAD_PLACEHOLDER\n')
span('assert not FINAL', "sha='30999", """assert MODE=='train' and not FINAL and not EVOLVE_DEFENSE
out=base/'training'/'R18_multi_v1'/'status.json'
out.parent.mkdir(parents=True,exist_ok=True)
checkpoint=out.parent/'latest.pt'
if not checkpoint.exists():
    if (out.parent/'metrics.json').exists():
        raise FileNotFoundError('R18 уже обучался, но latest.pt отсутствует')
    source=base/'training'/'R15_multi_v1'/'latest.pt'
    tmp=out.parent/'initial.part'
    shutil.copyfile(source,tmp)
    if not tmp.stat().st_size or tmp.stat().st_size!=source.stat().st_size:
        raise IOError('Incomplete checkpoint')
    tmp.replace(checkpoint)
    print('R18 · старт с копии R15.3')
else:
    print('R18 · продолжение с последнего сохранения')
""")
edit("'generator':'R15-paired-v1'", "'generator':'R18'")
edit("R15_COMPARE=str(int(COMPARE_ONLY))","R15_COMPARE='0'")
edit("R15_PROBE_BATCHES=str(PROBE_BATCHES)", "R15_PROBE_BATCHES='0'")
edit(",R17_TRANSFER=str(int(label=='B'))","")
edit("if MODE=='train' and not COMPARE_ONLY:", "if MODE=='train':")
edit("line.startswith(('R15',", "line.startswith(('R18 ·',")
s=s.replace("stage('R15 ·","stage('R18 ·")
s=s[:s.index('scores={}')]+"""print('R18 ·',MINUTES,'минут',out.parent,flush=True)
try:
    with tempfile.TemporaryDirectory(dir='/content') as temp:main(P(temp))
except Exception:
    r['error']=traceback.format_exc()[-4500:]
    stage('Ошибка на этапе '+r.get('stage','старт'))
    raise
info=json.loads((out.parent/'perf.json').read_text())
print('R18 · эпизоды',info['start'],'→',info['end'],'· повторов специализаций',info['specialReplays'])
"""
edit('PAYLOAD_PLACEHOLDER', "PAYLOAD='"+base64.b64encode(zlib.compress(json.dumps(data).encode(),9)).decode()+"'")
runner['source']=s.splitlines(True)
for cell in nb['cells']:
    cell['outputs']=[]
    cell['execution_count']=None
    compile(''.join(cell['source']),'cell','exec')
Path(sys.argv[2]).write_text(json.dumps(nb,ensure_ascii=False))
