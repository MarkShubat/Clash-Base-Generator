"""python tables_a6.py all.csv > G0-A6-scores.md"""
from check_a6 import rows, districts, models
import csv

for x in rows:
    for k in models+['P','G','L','F','dT','dV','rooms','wide','gain']:
        x[k] = float(x[k])
    x['noF'] = (10*x['Full']-x['F'])/9
for x in rows:
    x['beats'] = sum(x['Full']>y['Full'] for y in rows
                     if y['district']==x['district'] and y['kind']=='tournament')
    x['rank'] = 1+sum(x['Full']<y['Full'] for y in rows if y['district']==x['district'])
    x['oldRank'] = 1+sum(x['A0']<y['A0'] for y in rows if y['district']==x['district'])
with open('G0-A6.csv','w',newline='') as f:
    w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader()
    for r in rows:
        out = r.copy()
        for k in ['Area',*models[1:],'noF',*'DCWTZ','P','G','L','F','dT','dV','V']:
            out[k] = round(float(r[k]),6)
        w.writerow(out)
print("""# Оценки 110 баз R27.6

[Метод и ограничения](G0-A6.md) · [Компоненты в CSV](G0-A6.csv)

Места только внутри района среди всех серий, направление A0 → Full. В таблицах сортировка по Full без округления. Столбец «выше Т» показывает число турнирных ниже данной базы. noF — диагностика после просмотра результатов. Баллы не являются вероятностью защиты. Звёздочка обозначает новую базу, знак ~ означает другую версию YP. Короткое имя дополняется префиксом района и расширением .json.

## Интернетные исключения

Включены все, кто обошёл хотя бы одну турнирную по Full или получил высший Full среди интернетных района.

| База | ID | A0 | Full | noF | Выше Т |
|---|---|---:|---:|---:|---:|""")
for x in sorted(rows,key=lambda r:-r['Full']):
    if x['kind']=='internet' and (x['beats'] or not any(y['kind']=='internet' and y['district']==x['district'] and y['Full']>x['Full'] for y in rows)):
        print(f"| {x['name']} | {x['id']} | {x['A0']:.2f} | {x['Full']:.2f} | {x['noF']:.2f} | {x['beats']} |")
for s in districts:
    print(f"""
## {s}

| Место | База | ID | A0 | A2 | Core | Full | noF | Выше Т |
|---|---|---|---:|---:|---:|---:|---:|---:|""")
    for x in sorted([x for x in rows if x['district']==s],key=lambda r:r['rank']):
        name=x['name'][len(s)+1:]+dict(new=' ∗',revision=' ~',pilot='')[x['status']]
        print(f"| {x['oldRank']} → {x['rank']} | {name} | {x['id']} | {x['A0']:.2f} | {x['A2']:.2f} | {x['Core']:.2f} | **{x['Full']:.2f}** | {x['noF']:.2f} | {x['beats']} |")
