from pathlib import Path
import zipfile,hashlib,json,shutil
assert hashlib.sha256(Path('r23.1-night.zip').read_bytes()).hexdigest()=='43f553b60d959d89125182bd99519a152ca96df037d5e365fccc5df24ded6e73'
zipfile.ZipFile('r23.1-night.zip').extractall('v')
def edit(f,*pairs):
 p=Path('v')/('runner.py' if f=='runner' else 'trainer/'+('tests/' if f.startswith('test_') else '')+'rl/'+f+('' if f.endswith('html') else '.py'))
 s=p.read_text().replace('R23.1','R24').replace('R23_1_multi_v1','R24_multi_v1').replace('R23_1_night','R24').replace('r23.1-lease','r24-lease')
 for a,b in pairs:
  assert a in s,a
  s=s.replace(a,b)
 p.write_text(s)
 if p.suffix=='.py':compile(s,str(p),'exec')
edit('runner',("RANDOM_BASE_CHECK_INTERVAL=4096","RANDOM_BASE_CHECK_INTERVAL=settings['control']"),("env.update(R9_WORKERS","env.update(R24_LIMIT=str(settings['limit']),R9_WORKERS"),
 ("'paired_recent200_v1','clear21','paired22'","'paired22','paired24'"),("ck['objective']=='paired22' and ",""),("version=22","version=24"),("'R23_multi_v1'","'R23_1_multi_v1'"),
 ("""            floor = 90208
            if 'perf.json' in files and name != TARGET22:
                self.download(files['perf.json'], self.base/'perf.json')
                floor = max(floor,json.loads((self.base/'perf.json').read_text())['end'])
            for key in ('latest.pt','previous.pt'):""","""            parent=name!=TARGET22
            if parent:
                meta=self.base/'parent.json'
                self.download(files['metrics.json'],meta)
                m=json.loads(meta.read_text())
                if m['control22']['at']<106576:
                    raise ValueError('Дождись сохранения контроля R23.1 на 106576')
                print('R24 · контроль родителя',m['control22'],'best',m['best22'])
            for key in (('best.pt',) if parent else ('latest.pt','previous.pt')):"""),
 ("""                if torch.load(tmp,map_location='cpu',weights_only=True)['objective']!='paired22':
                    raise ValueError('Expected paired22')
                if episodes < floor:
                    raise ValueError('Checkpoint отстаёт от perf.json')""","""                ck=torch.load(tmp,map_location='cpu',weights_only=True)
                if ck['objective']=='paired22':
                    if not ck.get('best22') or episodes!=ck['best22']['at'] or episodes<102480 or (parent and ck['best22']!=m['best22']):
                        raise ValueError('Несогласованный best R23.1')
                elif parent or 'r24Origin' not in ck:
                    raise ValueError('Неверная версия checkpoint')
                del ck"""),("best22=snapshot.get('best22')","best24=snapshot.get('best24')"))
edit('raid22',('paired22','paired24'),("""    if a[0] == b[0]:
        return gain
    return (.10 if a[0] > b[0] else -.10) + .5 * gain""","    return gain"),("            sum(int(r['stars'] >= 2) for r in rows.values()),",""),("rank=rank)","rank=rank, twoPlus=sum(r['stars']>=2 for r in rows.values()),\n                withoutWizards=[sum(r[k] for key,r in rows.items() if key[0]!='wizard_valley') for k in ('clears','pct')]+[sum(key[0]!='wizard_valley' for key in rows)])"))
edit('objective',("""    failures = n - clears
    return (Fraction(clears, n), (stars - 3*clears)/failures if failures else 0,
            damage/n, hp/n)""","    return (Fraction(clears,n),damage/n)"),("'clears', 'starSum', 'pctSum', 'hpSum'","'clears', 'pctSum'"))
edit('train',("'paired_recent200_v1','clear21',OBJECTIVE","'paired22',OBJECTIVE"),("""        if ck.get('objective')!=OBJECTIVE:
            reset_return_head(net,opt)""","        # paired24 preserves the critic and Adam state."),
 ('best22','best24'),('control22','control24'),('version=22','version=24'),("    best24=ck","    start24=ck.get('r24Origin',step*B)\n    best24=ck"),('r22Origin=r22_origin','r24Origin=start24,r22Origin=r22_origin'),('r22Episodes=step*B-r22_origin','r24Episodes=step*B-start24'),('snapshot(states,active,step*B,r22_origin','snapshot(states,active,step*B,start24'),("['at']==r22_origin","['at']==start24"),("['at']!=r22_origin","['at']!=start24"),('(step*B-r22_origin)%INTERVAL','(step*B-start24)%INTERVAL'),('от начала R22 +\',B*step-r22_origin',"от начала R24 +',B*step-start24"),
 ("        def keep_training():","        limit24=int(os.environ.get('R24_LIMIT',0))\n        def keep_training():\n            if limit24 and (step-last)*B>=limit24:return False"),
 ("            return summary(data)","""            for outcome,_,_,rec in data:
                if outcome[0]==3 and not replay(board,rec):
                    raise RuntimeError('R24 control replay mismatch')
            return summary(data)"""),
 ("        def assess(*args","        def result_key(s):return (s[0]==3,s[1])\n        def assess(*args"),
 ("top=max(data,key=lambda row:row[0])","top=max(data,key=lambda row:result_key(row[0]))"),
 ("if list(score)>entry['score']","if result_key(score)>result_key(entry['score'])"),("if list(score)>d['records'].get(label,[])","if label not in d['records'] or result_key(score)>result_key(d['records'][label])"),("sum(v[1] for v in stats)/count","sum(v[3] for v in stats)/count"))
edit('raid15',("rank=[first['stars'],first['pct'],score[2]]","rank=[first['pct'],score[2]]\n    def key24(s):return s[0]==3,s[1],s[2]"),("lambda k:slots[k]['score']","lambda k:key24(slots[k]['score'])"),("slots[slot]['score']>=score","key24(slots[slot]['score'])>=key24(score)"))
edit('test_r15',('reward = .10 + .10 * tanh','reward = .20 * tanh'),('2 stars at 99% beat 1 at 40%','99% beats 40% regardless of stars'),('assertGreater(rank(4,19,650','assertLess(rank(4,19,650'),('assertGreater(rank(4,19,651,1','assertEqual(rank(4,19,651,1'),('assertGreater(rank(10','assertEqual(rank(10'))
edit('test_r22',('self.assertGreater(r.target((2,51),(1,95)),0)',"""self.assertGreater(r.target((1,81),(2,69)),0)
        self.assertEqual(r.targets([(2,71),(1,71)]),[0,0])
        for stars in range(3):
            self.assertEqual(r.targets([(3,100),(stars,99)]),[.5,-.5])"""),('[0,1,77]','[0,77]'))
edit('test_schedule15',('7 if default else 0','8 if default else 0'))
edit('dashboard',('r22Origin','r24Origin'),('best22','best24'),('def snapshot(','''def watch(states,active):
    from collections import Counter
    out=Counter()
    for d in active:
        rows=states[d].get('pairs',[])
        for a,b in zip(rows[::2],rows[1::2]):
            if a['source']!='human' or a['default']:continue
            wins=int(a['verified'] is True)+int(b['verified'] is True)
            out['pairs']+=1
            if wins==2:out['double/'+a['name']]+=1
            if a['finishOnly']:
                gap=abs(a['score'][1]-b['score'][1])
                out['finish']+=1
                out['gapSum']+=gap
                out['gap10']+=int(gap>=10)
                out['one']+=int(wins==1)
                out['both']+=int(wins==2)
                out['sameArmy']+=int(Counter(a['cards'][1])==Counter(b['cards'][1]))
            if a['style']=='policy':
                for r in (a,b):
                    prefix='policy/' if d=='wizard_valley' else 'other/'
                    out[prefix+'n']+=1
                    out[prefix+'near']+=int(95<=r['score'][1]<100)
                    out[prefix+'verified']+=int(r['verified'] is True)
    return dict(out)

def snapshot('''),('    return dict(utc=',"    return dict(watch24=watch(states,active) if all('verified' in r for r in window) else {},utc="),('    dest=Path(destination)',"""    db['watch']=watch(db['data'],m['active'])
    db['control']=m.get('control24')
    dest=Path(destination)"""))
edit('dashboard15.html',('R22','R24'),('r22Origin','r24Origin'),('best22','best24'),('version===22','version===24'),('db.best24.rank[1]','db.best24.twoPlus'),('db.best24.rank[2]','db.best24.rank[1]'),('b.score[0]-a.score[0]||damage(b)-damage(a)','damage(b)-damage(a)'),(' const panel=db.matched',""" const w=db.watch,n=w.finish||0
 out+=section('Добивания · всё окно без фильтров',table(['Пар','Разница, п.п.','≥10 п.п.','Одна 3★','Обе 3★','Та же армия'],[[n,n?(w.gapSum/n).toFixed(2):'—',w.gap10||0,w.one||0,w.both||0,w.sameArmy||0]]))
 out+=section('Две трёшки · недефолтные базы игроков',table(['База','Пар'],Object.entries(w).filter(([k])=>k.startsWith('double/')).map(([k,v])=>[esc(k.slice(7)),v])))
 if(db.control)out+=section('Контроль без магов',table(['Эпизод','3★','Средний %','N'],[db.best24,db.control].map(c=>[c.at,c.withoutWizards[0],(c.withoutWizards[1]/c.withoutWizards[2]).toFixed(2),c.withoutWizards[2]])))
 const panel=db.matched"""))
with zipfile.ZipFile('r24.zip','w',zipfile.ZIP_DEFLATED) as z:
 for name in zipfile.ZipFile('r23.1-night.zip').namelist():
  p=Path('v')/name
  if p.is_file():
   info=zipfile.ZipInfo(name)
   info.compress_type=zipfile.ZIP_DEFLATED
   z.writestr(info,p.read_bytes())
