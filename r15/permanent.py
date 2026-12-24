"""Build the CPU training notebook from a tested R15 release."""
import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'notebooks'
nb=json.loads((root/'R15.ipynb').read_text())
config,runner=nb['cells']
s=''.join(config['source']).replace('RANDOM_BASE_CHECK_INTERVAL=1024','RANDOM_BASE_CHECK_INTERVAL=4096')
config['source']=s.splitlines(True)
s=''.join(runner['source'])
marker='        env.update(R9_WORKERS='
assert s.count(marker)==1 and "sha='" in s
s=s.replace(marker,"""        env.update(R15_FAST='1',R15_NEXT='0',R15_FIXED='32',R15_PPO_THREADS='1',
                   R15_BATCH='1',R15_CACHE='verify')
"""+marker)
s=s.replace("r={'generator':'R15-paired-v1'", """if MODE!='train' or not (out.parent/'latest.pt').is_file():
    raise FileNotFoundError('R15 Perf требует training/R15_multi_v1/latest.pt')
r={'generator':'R15-Perf-v1'""")
assert 'R15 Perf требует' in s
runner['source']=s.splitlines(True)
for cell in nb['cells']:
    compile(''.join(cell['source']),'Perf','exec')
(root/'R15_Perf.ipynb').write_text(json.dumps(nb,ensure_ascii=False))
