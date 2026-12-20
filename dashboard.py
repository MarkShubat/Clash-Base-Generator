"""python dashboard.py training/R10_multi_v1 training/R11_multi_v1"""
import json,sys
from pathlib import Path
def snapshot(states,active,episodes,origin,evolve,rate,duration):
    from datetime import datetime,timezone
    def stats(rows):
        n=len(rows)
        return dict(n=n,clears=sum(r['score'][0]==3 for r in rows),
            stars=round(sum(r['score'][0] for r in rows)/n,3) if n else None,
            damage=round(sum(r['score'][1] for r in rows)/n,2) if n else None,
            haste1=sum('1' in r['events']['haste'] for r in rows),
            sparky=sum(r['events']['sparky']!='0' for r in rows),
            freeze=sum(r['events']['freeze']!='0' for r in rows))
    data={}
    total=[]
    for district in active:
        st=states[district]
        rows=[r for r in st.get('pairs',[]) if r['style']=='policy']
        total.extend(rows)
        data[district]=dict(policy=stats(rows),last64=stats(rows[-64:]),
            sources={k:stats([r for r in rows if r.get('source')==k]) for k in ('champion','mutation','human')},
            checks=st.get('checks',[])[-2:])
    return dict(utc=datetime.now(timezone.utc).isoformat(),episodes=episodes,r11Episodes=episodes-origin,
        evolve=evolve,nextBonus=rate if episodes-origin<duration else 0,
        window='policy within last 1024 pairs per district',policy=stats(total),districts=data)

def read(f):
    return json.loads(f.read_text(encoding='utf8'))
def extract(root):
    m=read(root/'metrics.json')
    data={}
    for d in m['active']:
        path=root/d
        r=m['results'][d]
        rows=[]
        for a in read(path/'pairs.json'):
            rows.append([a['step'],a['mode'],a['style'],*a['score'][:2],*[a['events'].get(k) for k in ['haste','freeze','sparky','carts']],a.get('cards'),a.get('human'),a.get('runStart'),a.get('source'),a.get('bonusRate'),a.get('bonusPaid'),a.get('evolve')])
        defense=[[e['step']-1,e['island'],len(e['trials']),int(bool(e.get('confirm'))),int(e['accepted'])] for e in read(path/'defense_history.json')] if (path/'defense_history.json').exists() else []
        totals={k:{c:v for c,v in x.items() if '/used/' in c or '/waves' in c} for k,x in r.get('stats',{}).items()}
        data[d]=[rows,defense,totals,r.get("checks",[])]
    return dict(evolve=m.get('evolve'),origin=m.get('r11Origin'),duration=m.get('hasteEpisodes'),rate=m.get('hasteBonus'),n=m['episodes'],start=m['start'],data=data)
HTML=r"""<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Столица · Обучение</title>
<style>
*{box-sizing:border-box}body{background:#101824;color:#e7eff9;font:15px system-ui;margin:auto;max-width:1120px;padding:18px}h1{font-size:clamp(26px,5vw,42px);margin:6px 0}small,p{color:#a7bbd2;line-height:1.55}section,select,button{background:#192638;color:inherit;border:1px solid #314259;border-radius:12px;padding:12px}section{margin:14px 0;overflow:auto}button,select{cursor:pointer;font:inherit;margin:3px 0}button{padding:5px}button:hover,select:hover{border-color:#64e3cd}b{color:#64e3cd}table{width:100%;text-align:right;border-collapse:collapse;white-space:nowrap}td,th{padding:8px 6px;border-bottom:1px solid #304055}th{color:#a7bbd2;font-size:13px}td:first-child,th:first-child{text-align:left}h2{font-size:19px;margin:4px 0 10px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:7px}.grid strong{display:block;font-size:26px}svg{vertical-align:middle}circle:hover{r:6}label{font-size:12px;color:#a7bbd2}select{display:block;width:100%;color:white;font-size:15px}</style>
<b>СТОЛИЦА КЛАНА　 /　 ОБУЧЕНИЕ</b><h1>Два захода на район</h1>
<div class=grid id=filters></div><main id=out></main>
<script>
const db=__DATA__,names={golem_quarry:'Карьер големов',barbarian_camp:'Лагерь варваров',wizard_valley:'Долина магов',balloon_lagoon:'Лагуна шаров',builders_workshop:'Мастерская',dragon_cliffs:'Драконьи утёсы',skeleton_park:'Парк скелетов',goblin_mines:'Шахты гоблинов'},colors=['#ffb771','#ff8187','#ba98fc','#75caff','#efdb79','#79e7bd','#d1d8ff','#a6dc67'],modes=['open','cap5','cap3','cap0'],islands=[...modes,'universal']
const el=id=>document.getElementById(id),esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
function menu(id,title,list){el('filters').insertAdjacentHTML('beforeend','<label>'+title+'<select id="'+id+'" onchange="draw()">'+list.map((x,i)=>'<option value="'+i+'">'+esc(x)+'</option>').join('')+'</select></label>')}
let ds=Object.keys(names),styles=['policy','explore','wild','archive','haste','freeze','sparky','carts']
menu('run','Прогон',Object.keys(db));menu('district','Район',['Все районы',...Object.values(names)]);menu('period','История',['Всё окно','Последняя половина','Первая половина','Последний запуск']);menu('cap','Шахтёры',['Все лимиты','Без лимита','До 5','До 3','Без шахтёров']);menu('style','Выбор армии',['Самостоятельно','Explore','Wild','Архив','Спешка','Заморозка','Спарки','Повозки','Все режимы']);menu('metric','График',['Трёшки','Звёзды','Урон']);menu('base','Базы R11',['Все базы','Чемпионы','Мутации','Человеческие']);menu('phase','Бонус R11',['Все этапы','Включён','Выключен'])
const val=id=>+el(id).value, sum=(a,f)=>a.reduce((s,r)=>s+Number(f(r)),0),pct=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—',table=(h,rows)=>'<table><tr>'+h.map(x=>'<th>'+x+'</th>').join('')+'</tr>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</table>',avg=(a,i)=>a.length?sum(a,r=>[+(r[3]===3),r[3],r[4]][i])/a.length:null
function spark(a,L,H,c){
 let g='',last='',i=val('metric')
 for(let j=0;j<8;j++){
 let rows=a.filter(r=>Math.floor((r[0]-L)*8/(H-L+1))===j),v=avg(rows,i)
 if(v===null){last='';continue}
 let x=6+j*24,y=41-36*v/[1,3,100][i],pt=x+','+y
 if(last)g+='<polyline fill="none" stroke-width="2" stroke="'+c+'" points="'+last+' '+pt+'"/>'
 g+='<circle cx="'+x+'" cy="'+y+'" r="3.5" fill="'+c+'"><title>'+((rows[0][0]+1)*16)+'–'+((rows.at(-1)[0]+1)*16)+' · '+(i===0?pct(v,1):v.toFixed(2)+(i===2?'%':''))+' · n='+rows.length+'</title></circle>';last=pt
 }
 return '<svg width="182" height="46">'+g+'</svg>'
}
function draw(){
let run=Object.values(db)[val('run')],D=run.data,keys=ds.filter(d=>D[d]&&(!val('district')||d===ds[val('district')-1])),cap=modes[val('cap')-1],style=styles[val('style')],period=val('period'),base=val('base'),all=[],def=[],lines=[],tot=[],lo=Infinity,hi=0
for(let d of keys){
 let [a,b,t]=D[d],l=a[0]?.[0]??0,h=a.at(-1)?.[0]??0,mid=Math.ceil((l+h)/2)
 if(period===1)l=mid;if(period===2)h=mid-1;if(period===3)l=Math.max(l,run.start/16)
 lo=Math.min(lo,l);hi=Math.max(hi,h)
 let z=a.filter(r=>r[0]>=l&&r[0]<=h&&(!cap||r[1]===cap)&&(!style||r[2]===style)&&(!base||r[12]===['','champion','mutation','human'][base])&&(!val("phase")||(r[13]!=null&&Number(r[13]>0)===(2-val("phase")))))
 all.push(...z);def.push(...b.filter(r=>r[0]>=l&&r[0]<=h))
 for(let [k,x] of Object.entries(t)){let [m,s]=k.split('_');if((!cap||cap===m)&&(!style||style===s))tot.push(x)}
 let c=colors[ds.indexOf(d)]
 lines.push(['<button style="color:'+c+'" onclick="el(\'district\').value='+(ds.indexOf(d)+1)+';draw()">'+names[d]+'</button>',z.length,pct(sum(z,r=>r[3]===3),z.length),avg(z,1)?.toFixed(2)??'—',z.length?avg(z,2).toFixed(1)+'%':'—',spark(z,l,h,c)])
}
let n=all.length,w=sum(all,r=>r[3]===3),html='<p>Счётчик обучения '+run.n+' · окно по районам '+(lo*16+1)+'–'+((hi+1)*16)+' · последний запуск с '+run.start+'. До 1 024 пар на район. Результаты на обучающих базах.</p>'
html+='<div class=grid>'+[['Пары атак',n],['Трёшки',pct(w,n)],['Звёзды',avg(all,1)?.toFixed(2)??'—'],['Урон',n?avg(all,2).toFixed(1)+'%':'—']].map(([k,v])=>'<section><small>'+k+'</small><strong>'+v+'</strong></section>').join('')+'</div>'
html+='<section><h2>Районы</h2>'+table(['Район','Пар','3 ★','Ø ★','Урон','8 интервалов →'],lines)+'<p>Нажми на район для детализации. Наведи на точку для значений. Пробел означает отсутствие выборки. Тип базы в R10 не записан.</p></section>'
if(run.origin!=null){
 let stats=(name,a)=>{let h=a.filter(r=>r[5]?.includes('1')),paid=a.filter(r=>r[14]>0);return [name,a.length,h.length,pct(h.length,a.length),paid.length,pct(sum(a,r=>r[3]===3),a.length),pct(sum(h,r=>r[3]===3),h.length)]}
 html+='<section><h2>Спешка в первой атаке</h2><p>Защита на конец запуска '+(run.evolve?'эволюционирует':'заморожена')+' · бонус +'+run.rate+' до '+(run.origin+run.duration)+' эпизодов. Выбор по текущим фильтрам. Для оценки привычки используй самостоятельный режим.</p>'+table(['Этап / база','Пар','Спешка 1','Доля','С бонусом','3 ★','3 ★ со спешкой'],[stats('Бонус активен',all.filter(r=>r[13]>0)),stats('Без бонуса',all.filter(r=>r[13]===0)),...['champion','mutation','human'].map((k,i)=>stats(['Чемпионы','Мутации','Люди'][i],all.filter(r=>r[12]===k)))])+'</section>'
 let checks=keys.flatMap(d=>D[d][3]),at=[...new Set(checks.map(c=>c.at))].sort((a,b)=>b-a)
 html+='<section><h2>Случайные базы · контроль</h2><p>Только самостоятельные атаки. Учитываются район и лимит шахтёров. Отдельная история проверок, до 32 точек. Результаты не входят в обучение.</p>'+(at.length?table(['Эпизод','База','Пар','3 ★','Ø ★','Урон'],at.flatMap(v=>['fixed','fresh'].map(k=>{let a=checks.filter(c=>c.at===v&&c.kind===k).flatMap(c=>Object.entries(c.results).filter(([m])=>!cap||cap===m).map(x=>x[1])),n=sum(a,x=>x.n);return [v,k==='fixed'?'Постоянная':'Новая',n,pct(sum(a,x=>x.clears),n),n?(sum(a,x=>x.stars*x.n)/n).toFixed(2):'—',n?(sum(a,x=>x.pct*x.n)/n).toFixed(1)+'%':'—']}))):'Проверок пока нет')+'</section>'
}
let rows=['Спешка','Заморозка','Спарки','≥ 2 повозок'].map((k,i)=>{let a=all.filter(r=>r[5+i]!=null),f=j=>sum(a,r=>r[5+i].includes(j)),b=a.filter(r=>r[5+i]!=='0');return [k,f('1'),f('2'),b.length,pct(b.length,a.length),pct(sum(b,r=>r[3]===3),b.length)]})
html+='<section><h2>Стратегии за период</h2>'+table(['Выбор','Атака 1','Атака 2','Пар','Доля','3 ★ с выбором'],rows)+'<p>В обеих атаках одной пары выбор засчитывается один раз в столбце «Пар». Связь с трёшками зависит и от сложности баз.</p></section>'
let detailed=all.filter(r=>r[9]),live=detailed.length>0
let cards=new Set(live?detailed.flatMap(r=>r[9].flat()):tot.flatMap(t=>Object.keys(t).filter(k=>k.includes('/used/')).map(k=>k.split('/')[2])))
let mix=[...cards].sort().map(k=>[esc(k),...[1,2].map(j=>{let a=detailed.filter(r=>r[9][j-1]);return live?pct(sum(a,r=>r[9][j-1].includes(k)),a.length):pct(sum(tot,t=>t[j+'/used/'+k]||0),sum(tot,t=>t[j+'/waves']||0))})])
if(!live&&(base||!n))mix=[]
html+='<section><h2>Составы и заклинания</h2><p>'+(live?'За период · '+detailed.length+' пар с составами.':'Накопительно с учётом предыдущего обучения. Период не применяется. R10 не хранит полные составы по времени.')+'</p>'+table(['Доля атак с картой','Атака 1','Атака 2'],mix)+'</section>'
if(live)html+='<section><h2>Спешка в той же атаке</h2>'+table(['Юнит','Атака 1','Атака 2'],['Mega Sparky','Mountain Golem'].map(k=>[k,...[0,1].map(j=>{let a=detailed.filter(r=>r[9][j]?.includes(k));return pct(sum(a,r=>r[9][j].includes('Endless Haste')),a.length)+' · n='+a.length})]))+'</section>'
html+='<section><h2>Защита по островам</h2><p>Те же районы и период. Фильтры армии и типа базы к мутациям не относятся. Прочерк означает отсутствие записей.</p>'+table(['Остров','Раунды','Мутации','Подтверждения','Принято'],islands.map(k=>{let a=def.filter(r=>r[1]===k);return [k,a.length||'—',...[2,3,4].map(i=>a.length?sum(a,r=>r[i]):'—')]}))+'</section>'
if(run.origin==null&&(base||val('phase')))html='<p>В R10 нет разбивки по источнику и этапу бонуса. Сбрось эти два фильтра.</p>'+html
el('out').innerHTML=html
}
draw()</script></html>"""
def generate(paths,destination):
    runs={Path(p).name:extract(Path(p)) for p in paths}
    if not runs:raise SystemExit(__doc__)
    dest=Path(destination)
    temp=dest.with_suffix('.html.part')
    temp.write_text(HTML.replace('__DATA__',json.dumps(runs,separators=(',',':')).replace('<',r'\u003c')),encoding='utf8')
    temp.replace(dest)
if __name__=='__main__':
    generate(sys.argv[1:],'dashboard.html')

