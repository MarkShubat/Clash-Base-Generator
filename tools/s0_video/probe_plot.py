"""Generate a local SVG of measured positions, showing no interpolated targets."""
import json,sys
from pathlib import Path
from math import dist
rows=[json.loads(line) for path in sys.argv[1:] for line in Path(path).read_text().splitlines()]
p=(16057/512,12194/512)
def X(x):return 470+(x-p[0])*820
def Y(y):return 487+(y-p[1])*820
def emit(s):print(s)
def text(x,y,s,size=17,weight=400,color='#203348'):
    emit(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}">{s}</text>')
emit('<svg xmlns="http://www.w3.org/2000/svg" width="980" height="680" viewBox="0 0 980 680" font-family="DejaVu Sans,sans-serif"><rect width="980" height="680" fill="#fafbfd"/>')
text(46,46,'Спарки · выбор цели около точки после отдачи',28,700)
text(46,78,'Сид 300038   /   диагностическая высадка   /   смещение в клетках',18)
for x,c,s in [(110,'#008577','Улей'),(280,'#be5b20','ПВО'),(445,'#172c42','Точка из боя')]:
    emit(f'<circle cx="{x}" cy="112" r="6" fill="{c}"/>')
    text(x+15,118,s)
for i in range(-4,5):
    x=X(p[0]+i/10)
    emit(f'<path d="M{x} 138V570" stroke="#d8e1ea"/>')
    text(x-15,592,f'{i/10:.1f}',14)
for i in range(-4,2):
    y=Y(p[1]+i/10)
    emit(f'<path d="M100 {y}H840" stroke="#d8e1ea"/>')
    text(57,y+5,f'{i/10:.1f}',14)
text(60,139,'ΔY',15,700)
text(845,592,'ΔX',15,700)
for u,v,k,x,y,t in rows:
    if k not in (1,136) or abs(x-p[0])>.45 or not -.42<=y-p[1]<=.10:continue
    color='#008577' if k==1 else '#be5b20'
    emit(f'<circle cx="{X(x):.2f}" cy="{Y(y):.2f}" r="3.4" fill="{color}"/>')
emit('<path d="M470 487V292" stroke="#172c42" stroke-width="2"/><circle cx="470" cy="487" r="8" fill="#172c42" stroke="white" stroke-width="2"/><circle cx="470" cy="292" r="7" fill="#008577" stroke="#172c42" stroke-width="2"/><rect x="486" y="365" width="173" height="42" rx="7" fill="#172c42"/>')
text(500,393,'ΔY = −0,238',20,700,'white')
text(46,633,'Для высадки ратуша помечена разрушенной, у X = 38 открыт проход.',17)
text(46,659,'Точки показывают первый выбор новой Спарки. Ось Y направлена вниз.',17)
emit('</svg>')
