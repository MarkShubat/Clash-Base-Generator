"""Generate an isolated two-cell A/B notebook from the released R15."""
import json
from pathlib import Path

root=Path(__file__).resolve().parents[1]
nb=json.loads((root/'notebooks/R15.ipynb').read_text())
config,runner=nb['cells']
config['source']=(''.join(config['source']).replace("'600'","'30'")+"""
B_PPO_THREADS=1  # 1 для сравнения, затем можно проверить 2
B_GPU_BATCH=8    # применяется только на CUDA
""").splitlines(True)
code=''.join(runner['source'])
start=code.index('out=base/')
end=code.index("sha=",start)
code=code[:start]+'''assert MODE=='train' and not COMPARE_ONLY and not EVOLVE_DEFENSE
experiment=base/'training'/'R15_AB'/time.strftime('%Y%m%d-%H%M%S',time.gmtime())
experiment.mkdir(parents=True)
snapshot=experiment/'input.pt'
shutil.copyfile(base/'training/R15_multi_v1/latest.pt',snapshot)
shutil.copytree(base/'hall_of_fame',experiment/'hall_of_fame')
out=experiment/'status.json'
'''+code[end:]
code=code.replace("env.update(R9_WORKERS=", """env.update(R15_FAST=str(int(fast)),R15_FIXED='32' if fast else '8',
                   R15_PPO_THREADS=str(B_PPO_THREADS if fast else 1),
                   R15_BATCH=str(B_GPU_BATCH if fast else 1),R15_CACHE='verify' if fast else 'off')
        env.update(R9_WORKERS=""")
start=code.index("cp=out.parent/")
end=code.index("PAYLOAD='",start)
code=code[:start]+code[end:]
code=code[:code.rindex('\ntry:')]+"""
scores={}
for fast,label in [(False,'A'),(True,'B')]:
    RANDOM_BASE_CHECK_INTERVAL=4096 if fast else 1024
    out=experiment/label/'R15_bench'/'status.json'
    out.parent.mkdir(parents=True)
    shutil.copyfile(snapshot,out.parent/'latest.pt')
    r=dict(generator='R15-AB-'+label,commit=sha,attempts=[])
    print('R15',label,out.parent)
    try:
        with tempfile.TemporaryDirectory(dir='/content') as temp:main(P(temp))
    except Exception:
        r['error']=traceback.format_exc()[-4500:]
        stage('Ошибка на этапе '+r.get('stage','старт'))
        raise
    info=json.loads((out.parent/'perf.json').read_text())
    info['eps']=(info['end']-info['start'])/info['elapsed']
    scores[label]=info
    print(label,info)
    (experiment/'comparison.json').write_text(json.dumps(scores,indent=2))
assert scores['A']['start']==scores['B']['start']
print('B/A', round(scores['B']['eps']/scores['A']['eps'],3),experiment)
"""
runner['source']=code.splitlines(True)
for c in nb['cells']:
    compile(''.join(c['source']),'ab','exec')
(root/'notebooks/R15_AB.ipynb').write_text(json.dumps(nb,ensure_ascii=False))

# Second comparison uses the previous fast configuration in both arms.
second=json.loads(json.dumps(nb))
for cell in second['cells']:
    source=''.join(cell['source'])
    for old,new in [
        ("'R15_AB'","'R15_Perf2'"),
        ("B_PPO_THREADS=1","B_PPO_THREADS=2"),
        ("R15_FAST=str(int(fast)),R15_FIXED='32' if fast else '8'",
         "R15_FAST='1',R15_NEXT=str(int(fast)),R15_FIXED='32'"),
        ("R15_BATCH=str(B_GPU_BATCH if fast else 1)","R15_BATCH=str(B_GPU_BATCH)"),
        ("R15_CACHE='verify' if fast else 'off'","R15_CACHE='verify'"),
        ("4096 if fast else 1024","4096"),
        ("'R15-AB-'","'R15-Perf2-'")]:
        source=source.replace(old,new)
    compile(source,'perf2','exec')
    cell['source']=source.splitlines(True)
assert source.index("sha='")<source.index("'commit':sha")
assert "R15_NEXT=str(int(fast))" in source
(root/'notebooks/R15_Perf2.ipynb').write_text(json.dumps(second,ensure_ascii=False))

# Equal-budget experiment. Both arms use the production CPU settings.
probe=json.loads(json.dumps(second))
probe['cells'][0]['source']=[line for line in probe['cells'][0]['source']
                              if not line.startswith(('B_GPU_BATCH=', 'B_PPO_THREADS='))]
probe['cells'][0]['source']+=['\nPROBE_BATCHES=32  # 512 эпизодов на вариант, кратно числу районов\n']
runner=probe['cells'][1]
code=''.join(runner['source'])
for old,new in [
    ("'R15_Perf2'", "'R15_PPO_probe'"),
    ("'R15-Perf2-'", "'R15-PPO-probe-'"),
    ("R15_NEXT=str(int(fast))", "R15_NEXT='0',R15_PROBE_BATCHES=str(PROBE_BATCHES),R15_PPO_EPOCHS='2' if fast else '3'"),
    ("R15_PPO_THREADS=str(B_PPO_THREADS if fast else 1)", "R15_PPO_THREADS='1'"),
    ("R15_BATCH=str(B_GPU_BATCH)", "R15_BATCH='1'"),
    ("assert MODE=='train'", "assert not FINAL and PROBE_BATCHES>0 and PROBE_BATCHES%len(DISTRICTS)==0\nassert MODE=='train'")]:
    assert code.count(old)==1,old
    code=code.replace(old,new)
code+="""
assert scores['A']['end']==scores['B']['end']==scores['A']['start']+16*PROBE_BATCHES
panels={}
for label,epochs in [('A',3),('B',2)]:
    info=scores[label]
    assert info['ppoEpochs']==epochs and info['probeBatches']==PROBE_BATCHES
    metrics=json.loads((experiment/label/'R15_bench'/'metrics.json').read_text())
    assert metrics['episodes']==info['end']
    states=[metrics['results'][s] for s in metrics['active']]
    rows=[r for st in states for r in st['diagnostics'] if info['start']<r['at']<=info['end']]
    info['drift']={k:sum(r[k] for r in rows if k in r)/sum(k in r for r in rows)
                   for k in sorted({k for r in rows for k in r if k.startswith(('kl','clip'))})}
    panels[label]={(s,r['kind'],r['board'],m,r['seeds'][m]):(v['clears'],v['stars'],v['pct'])
                   for s,st in zip(metrics['active'],states)
                   for r in st['panel'] if r['at']==info['end'] for m,v in r['results'].items()}
a,b=panels['A'],panels['B']
assert a and a.keys()==b.keys()
scores['matched']={}
for kind in sorted({key[1] for key in a}):
    keys=[key for key in a if key[1]==kind]
    scores['matched'][kind]=dict(n=len(keys),A=sum(a[k][0] for k in keys),B=sum(b[k][0] for k in keys),
        gained=sum(b[k][0]>a[k][0] for k in keys),lost=sum(b[k][0]<a[k][0] for k in keys),
        deltaStars=sum(b[k][1]-a[k][1] for k in keys)/len(keys),
        deltaPct=sum(b[k][2]-a[k][2] for k in keys)/len(keys))
(experiment/'comparison.json').write_text(json.dumps(scores,indent=2))
print(scores['matched'])
"""
runner['source']=code.splitlines(True)
for cell in probe['cells']:
    compile(''.join(cell['source']),'ppo-probe','exec')
(root/'notebooks/R15_PPO_probe.ipynb').write_text(json.dumps(probe,ensure_ascii=False))
