"""Build an isolated R17 A/B experiment from the released R16 notebook."""
import base64,json,zlib,sys
from pathlib import Path
here=Path(__file__).resolve().parent
nb=json.loads(Path(sys.argv[1]).read_text())
cfg,runner=nb['cells']
src=runner['source']
i,= [i for i,l in enumerate(src) if l.startswith('PAYLOAD=')]
data=json.loads(zlib.decompress(base64.b64decode(src[i].split("'")[1])))
data['rl/transfer.py']=(here/'transfer.py').read_text()
s=data['rl/train.py']
def edit(a,b):
    global s
    if s.count(a)!=1: raise ValueError(a)
    s=s.replace(a,b)
edit('from rl import perf, lab',"""from rl import perf, lab
from rl.transfer import Transfer
TRANSFER=os.getenv('R17_TRANSFER','0')=='1'""")
edit('    net=Policy(n).to(device)',"""    if TRANSFER and (not probe_count or lab.LEARN or path.name!='R15_bench'):
        raise ValueError('R17 requires isolated R15.3 CPU probe')
    net=Policy(n).to(device)""")
edit('legal=limits(legal,counts,miner,mode)',"""legal=limits(legal,counts,miner,mode)
                        if TRANSFER:free_mask=np.append(legal,False)""")
edit('c=choose(preview,legal,1)[0]',"""c=choose(preview,legal,1)[0]
                        if TRANSFER and rows and not perf.NEXT:
                            rows[-1]+=(free_mask,)""")
edit('memory=lab.Memory()', 'memory=Transfer() if TRANSFER else lab.Memory()')
edit('rehearsal=memory.take() if lab.LEARN else None\n            if lab.LEARN:', 'rehearsal=memory.take() if lab.LEARN or TRANSFER else None\n            if lab.LEARN or TRANSFER:')
edit('rehearsals=memory.count,','rehearsals=memory.count,specialReplays=getattr(memory,"special",0),acceptedDemos=getattr(memory,"accepted",0),')
edit('loss=-.01*lp[good].mean()',"""loss=-.01*lp[good].mean()
            if TRANSFER:
                army_choices=f[good,-1].bool()
                if army_choices.any():loss=loss-.04*lp[good][army_choices].mean()""")
data['rl/train.py']=s
for p in ('rl/train.py','rl/transfer.py'):compile(data[p],p,'exec')
src[i]="PAYLOAD='"+base64.b64encode(zlib.compress(json.dumps(data).encode(),9)).decode()+"'\n"
for cell in (cfg,runner):
    lines=[]
    for line in cell['source']:
        if not line.startswith('PAYLOAD='):
            line=line.replace('R16','R17').replace("R15_LEARN=str(int(label=='B'))","R15_LEARN='0',R17_TRANSFER=str(int(label=='B'))").replace("info['gae']==(label=='B')","not info['gae']")
        lines.append(line)
    cell['source']=lines
    cell['outputs']=[]
    cell['execution_count']=None
    compile(''.join(lines),'notebook','exec')
code=''.join(runner['source'])
assert "R17_TRANSFER=str(int(label=='B'))" in code and 'R17_AB' in code and "not info['gae']" in code
summary="""
for label in ('A','B'):
    info=scores[label]
    root=experiment/label/'R15_bench'
    recent=[r for district in DISTRICTS for r in json.loads((root/district/'pairs.json').read_text())
            if r.get('runStart')==info['start'] and r['source']=='human' and r['style']=='policy' and not r['default']]
    def report(group):
        return dict(n=len(group),wins=sum(r.get('verified') is True and r['score'][0]==3 for r in group),
                    twoPlus=sum(r['score'][0]>=2 for r in group),
                    damage=sum(r['score'][1] for r in group)/max(1,len(group)))
    info['humanPolicy']={mode:report([r for r in recent if mode=='all' or r['mode']==mode])
                         for mode in ('all','cap5','cap3','cap0','open')}
    print(label,info['humanPolicy']['cap5'],'specialReplays',info.get('specialReplays',0))
"""
body=''.join(runner['source'])
marker="(experiment/'comparison.json').write_text"
assert marker in body
pos=body.rindex(marker);body=body[:pos]+summary+body[pos:]
compile(body,'runner','exec')
runner['source']=body.splitlines(True)
Path(sys.argv[2]).write_text(json.dumps(nb,ensure_ascii=False))
