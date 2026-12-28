"""Freeze the actual R25 baseline, including the original seeds, by geometry ID."""
from rl import raid22


def restore_plan(st, origin):
    plan=st.get('controlPlan26')
    if plan is None:
        plan=[]
        for group in ('panel','panel21'):
            for r in st[group]:
                if r['at']==origin:
                    plan.append(dict(group=group,kind=r.get('kind','extra'),
                                     board=r['board'],seeds=dict(r['seeds'])))
    if sorted(p['kind'] for p in plan)!=['default','extra','extra','other','tournament','validation']:
        raise ValueError('Incomplete baseline for R26')
    for p in plan:
        validation=p['kind']=='validation'
        catalog=st['validation'] if validation else st['catalog']
        bid=p['board']
        if (bid not in catalog or set(p['seeds'])!=set(raid22.MODES)
                or (not validation and catalog[bid]['default']!=(p['kind']=='default'))
                or bid in (st['catalog'] if validation else st['validation'])):
            raise ValueError('R26: changed or missing control board '+bid)
    st['controlPlan26']=plan


def evaluate(st,humans,held,at,origin,assess):
    for p in st['controlPlan26']:
        group,bid,seeds=p['group'],p['board'],p['seeds']
        board=(held if p['kind']=='validation' else humans)[bid]
        results={m:assess(board,m,[seeds[m]]) for m in raid22.MODES}
        row=dict(at=at,board=bid,seeds=seeds,results=results)
        if group=='panel':
            row['kind']=p['kind']
        else:
            row['name']=st['catalog'][bid]['name']
        st[group].append(row)
    for group,size in [('panel',124),('panel21',64)]:
        rows=st[group]
        st[group]=[r for r in rows if r['at']==origin]+[r for r in rows if r['at']!=origin][-size:]


def select_best(best,current,reference):
    if current['identity']!=reference['identity'] or current['n']!=reference['n']:
        raise ValueError('R26: control identity mismatch, refusing comparison')
    if best and best['identity']!=current['identity']:
        raise ValueError('R26: invalid best identity')
    return current if not best or current['rank']>best['rank'] else best
