"""Generate the two CPU notebooks after rebuild.py and ab.py."""
import json
from pathlib import Path

folder=Path(__file__).resolve().parents[1]/'notebooks'
def replace(src,old,new):
    if src.count(old)!=1:raise ValueError(old)
    return src.replace(old,new)

def build(experiment):
    template='R15_PPO_probe' if experiment else 'R15'
    name='R16' if experiment else 'R15_3'
    nb=json.loads((folder/(template+'.ipynb')).read_text())
    config,runner=nb['cells']
    cfg=''.join(config['source'])
    code=''.join(runner['source'])
    cfg=replace(cfg,'RANDOM_BASE_CHECK_INTERVAL=1024','RANDOM_BASE_CHECK_INTERVAL=4096')
    cfg=replace(cfg,"MODE=os.getenv('R15_MODE','train') # train или bench","MODE='train'")
    inject="        env.update(CUDA_VISIBLE_DEVICES='',R15_NATIVE='0',R15_SYSTEM='0',"
    if experiment:
        cfg=cfg[:cfg.index('PROBE_BATCHES=')].rstrip()+'\n'
        cfg=replace(cfg,"MINUTES=int(os.getenv('R15_MINUTES','30'))","MINUTES=1  # Время не ограничивает опыт")
        cfg='# R16 · B — эксперимент, затем A — R15.3. Только копии.\nEPISODES_PER_ARM=4096  # 1024 для короткой проверки, кратно 128\n'+cfg
        cfg+="assert type(EPISODES_PER_ARM) is int and EPISODES_PER_ARM>0 and EPISODES_PER_ARM%128==0\nPROBE_BATCHES=EPISODES_PER_ARM//16\n"
        code=replace(code,"'R15_PPO_probe'","'R16_AB'")
        code=replace(code,"'R15-PPO-probe-'","'R16-AB-'")
        code=replace(code,"for fast,label in [(False,'A'),(True,'B')]:","for label in ('B','A'):\n    print('Запуск', 'R16' if label=='B' else 'R15.3', EPISODES_PER_ARM,flush=True)")
        code=replace(code,"R15_PPO_EPOCHS='2' if fast else '3'","R15_PPO_EPOCHS='2'")
        code=replace(code,"[('A',3),('B',2)]","[('A',2),('B',2)]")
        code=replace(code,"    scores[label]=info","""    assert info['gae']==(label=='B') and not info['compiled'] and not info['processBatches']
    info['variant']='R16' if label=='B' else 'R15.3'
    scores[label]=info""")
        inject+="R15_STABLE='0',R15_LEARN=str(int(label=='B')))\n"
    else:
        cfg='# R15.3 · продолжение основного R15, CPU, два прохода PPO\n'+cfg
        code=replace(code,"out=base/'training'/('R15_multi_v1' if MODE=='train' else 'R15_bench')/'status.json'","assert MODE=='train' and not COMPARE_ONLY and not EVOLVE_DEFENSE\nout=base/'training/R15_multi_v1/status.json'")
        start=code.index('if not cp.exists()')
        end=code.index("PAYLOAD='",start)
        code=code[:start]+"""if not cp.is_file():raise FileNotFoundError('Нет основного latest.pt R15')
print('Продолжение R15.3',cp)
"""+code[end:]
        inject+="R15_STABLE='1',R15_LEARN='0',R15_PROBE_BATCHES='0',\n                   R15_FAST='1',R15_NEXT='0',R15_FIXED='32',R15_PPO_EPOCHS='2',R15_PPO_THREADS='1',R15_BATCH='1',R15_CACHE='verify')\n"
    key="        env.update(R9_WORKERS="
    code=replace(code,key,inject+key)
    for cell,src in zip(nb['cells'],[cfg,code]):
        compile(src,name,'exec')
        cell['source']=src.splitlines(True)
    (folder/(name+'.ipynb')).write_text(json.dumps(nb,ensure_ascii=False))

for experiment in (False,True):build(experiment)
