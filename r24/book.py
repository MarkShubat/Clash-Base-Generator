import json,hashlib,re,sys
from pathlib import Path
book=json.loads(Path('R23_1_night.ipynb').read_text())
for i,c in enumerate(book['cells']):
 c.update(outputs=[],execution_count=None,metadata={})
 s=''.join(c['source']).replace('R23.1','R24').replace('R23_1_multi_v1','R24_multi_v1')
 if i==0:
  s="""# R24 · первый запуск из R23.1 best после контроля 106576. Далее — своё сохранение.
# Настройки применяются при запуске обеих ячеек. Лимиты действуют до первого достигнутого.
MINUTES = 600          # минут, включая стартовый контроль
MAX_EPISODES = 0       # новых эпизодов за запуск, 0 без лимита, иначе кратно 16
WORKERS = 2            # 0 автоматически
DASHBOARD_MINUTES = 120 # 0 только в конце
CONTROL_INTERVAL = 4096 # эпизодов от старта R24, кратно 16. Для сравнимости сохраняй 4096.
assert all(type(v) is int and v>=0 for v in (MAX_EPISODES,WORKERS,DASHBOARD_MINUTES,CONTROL_INTERVAL))
assert MINUTES>0 and CONTROL_INTERVAL>0 and CONTROL_INTERVAL%16==MAX_EPISODES%16==0
CONFIG=dict(minutes=MINUTES,workers=WORKERS,dashboard=DASHBOARD_MINUTES,limit=MAX_EPISODES,control=CONTROL_INTERVAL)
""" + re.sub(r'CONFIG = dict.*','',s[s.index('# Столбцы'):])
 else:
  for key,val in zip(['RELEASE','LEASE','SHA256'],[sys.argv[1],sys.argv[2],hashlib.sha256(Path('r24.zip').read_bytes()).hexdigest()]):
   s=re.sub('^'+key+'=.*',key+'='+repr(val),s,flags=re.M)
 compile(s,'cell','exec')
 c['source']=s.splitlines(True)
 if not i:exec(s)
Path('R24.ipynb').write_text(json.dumps(book,ensure_ascii=False,indent=1))
