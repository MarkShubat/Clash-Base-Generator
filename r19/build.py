import json
from pathlib import Path

here = Path(__file__).resolve().parent
books = here.parent/'notebooks'
nb = json.loads((books/'R18.ipynb').read_text())
cfg, runner = nb['cells']
cfg['source'][0] = '# R19 · Drive API · 600 минут · секрет R19_DRIVE_OAUTH\n'
cfg['source'] = [line.replace('DASHBOARD_MINUTES=10 ', 'DASHBOARD_MINUTES=120 ') for line in cfg['source']]
s = ''.join(runner['source'])
s = s[:s.index('from google.colab import drive')] + (here/'storage.py').read_text() + '''
workspace = tempfile.TemporaryDirectory(dir='/content', prefix='r19-')
base = P(workspace.name)
store = DriveStore(connect(), base, DISTRICTS)
store.restore()
''' + s[s.index('src=base'):]
s = s[:s.index('if not checkpoint.exists():')] + s[s.index("sha='30999be"):]
s = s.replace("'generator':'R18'", "'generator':'R19'")
s = s.replace('                    log=(log+', """                    if line.startswith('R18 perf '):
                        store.sync()
                    log=(log+""")
s = s.replace("        stage('Готово · '+MODE)", """        stage('Готово · '+MODE)
        store.sync(final=True)""")
s = s.replace("    out.write_text(json.dumps(r,ensure_ascii=False,indent=2))",
              """    out.write_text(json.dumps(r,ensure_ascii=False,indent=2))
    store.guard()
    store.put(P('status.json'),out)""")
s = s.replace("print('R18 · эпизоды'", "print('R19 · эпизоды'")
s += '\nworkspace.cleanup()\n'
assert s.count('store.sync(')==2 and 'drive.mount' not in s and 'R15_multi_v1' not in s
runner['source'] = s.splitlines(True)
for cell in nb['cells']:
    cell.update(outputs=[],execution_count=None)
    compile(''.join(cell['source']), 'R19', 'exec')
(books/'R19.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=1)+'\n')
