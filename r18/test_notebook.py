"""Run after build: python r18/test_notebook.py notebooks/R18.ipynb"""
import json, shutil, sys, tempfile
from pathlib import Path
cfg,run=json.loads(Path(sys.argv[1]).read_text())['cells']
settings={}
exec(''.join(cfg['source']),settings)
assert settings['MINUTES']==600 and settings['MODE']=='train'
body=''.join(line for line in run['source'] if not line.startswith('PAYLOAD='))
assert all(k not in body for k in ('R17_AB','EPISODES_PER_ARM','comparison.json','for label in'))
assert body.count('main(P(temp))')==1
init=body[body.index("out=base/'training'"):body.index("sha='30999")]
with tempfile.TemporaryDirectory() as tmpdir:
    base=Path(tmpdir)
    src=base/'training/R15_multi_v1/latest.pt'
    src.parent.mkdir(parents=True)
    src.write_bytes(b'original')
    exec(init)
    assert checkpoint==base/'training/R18_multi_v1/latest.pt'
    assert checkpoint.read_bytes()==src.read_bytes()
    checkpoint.write_bytes(b'continued')
    exec(init)
    assert checkpoint.read_bytes()==b'continued' and src.read_bytes()==b'original'
    checkpoint.unlink()
    (checkpoint.parent/'metrics.json').write_text('{}')
    try:exec(init)
    except FileNotFoundError:pass
    else:raise AssertionError('lost checkpoint must not silently reset')
