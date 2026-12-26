import ast
import json

def validate(rows):
    if type(rows)!=list or len(rows)!=16:
        raise ValueError('Нужно ровно 16 строк FOCUS')
    for i,row in enumerate(rows,1):
        if type(row)!=list or len(row)!=3 or any(type(n)!=int or not 0<=n<=100 for n in row):
            raise ValueError(f'Строка {i} FOCUS требует три целых числа от 0 до 100')
    result={}
    for label,group in [('Семь районов',rows[:9]),('Утёсы',rows[9:])]:
        free=[100-sum(col) for col in zip(*group)]
        for i,n in enumerate(free,1):
            if n<0:raise ValueError(f'{label}, столбец {i} — сумма {100-n}%')
        result[label]=free
    return result

def read_saved(raw):
    source=''.join(json.loads(raw)['cells'][0]['source'])
    if len(source)>32000:raise ValueError('Слишком большая ячейка')
    values=[stmt.value for stmt in ast.parse(source).body if isinstance(stmt,ast.Assign)
            and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name) and stmt.targets[0].id=='FOCUS']
    if len(values)!=1:raise ValueError('Нужна одна таблица FOCUS в первой ячейке')
    rows=ast.literal_eval(values[0])
    validate(rows)
    return rows

def publish(path,rows):
    totals=validate(rows)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(rows))
    tmp.replace(path)
    print('R21 · свободный выбор (%)',totals,flush=True)
