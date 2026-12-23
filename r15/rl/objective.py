"""Terminal objective for a whole raid. No dependency on engine or Torch."""
from fractions import Fraction

OBJECTIVE = 'paired_clear_v1'


def reward(score):
    return int(score[0] == 3)


def series_rank(clears, stars, damage, hp, n):
    """Compare empirical series lexicographically. Stars include clears."""
    if not n or not 0 <= clears <= n:
        raise ValueError((clears, n))
    failures = n - clears
    return (Fraction(clears, n), (stars - 3*clears)/failures if failures else 0,
            damage/n, hp/n)


def quality(entry):
    return series_rank(entry['clears'], *entry['total'], entry['tries'])


def panel_rank(results):
    # All modes have the same four fixed seeds. Keep the stored rank JSON-safe.
    if not results or any(r['n'] != 4 for r in results.values()):
        raise ValueError('Expected four fixed trials per mode')
    return [sum(r[k] for r in results.values())
            for k in ('clears', 'starSum', 'pctSum', 'hpSum')]


def prepare_district(st, at):
    if 'r15Start' in st:
        return
    # Keep populations, schedule position and pinned layouts. Old family totals
    # have no clear counts, so they cannot be ranked under this objective.
    for key in ('panel','checks','recent','fixed','fixedAt','fixedBoard','humanFamilies',
                'diagnostics','lifetime','replays','wallChanges','diversity','r13Start'):
        st.pop(key, None)
    st.update(r15Start=at, score=[], pairs=[], history=[], stats={}, humanStats={},
              records={}, elites={mode:{} for mode in st['elites']})
    if 'r13Human' in st:
        st['r15Human'] = st.pop('r13Human')


def cohort(rows):
    n = len(rows)
    wins = sum(r['reward'] for r in rows)
    failed = [r for r in rows if not r['reward']]
    return dict(n=n, positives=wins, rate=wins/n if n else None,
                replayMismatch=sum(r.get('verified') is False for r in rows),
                failStars=sum(r['score'][0] for r in failed)/len(failed) if failed else None,
                pct=sum(r['score'][1] for r in rows)/n if n else None,
                hp=sum(r['score'][2] for r in rows)/n if n else None)


def monitor(rows):
    custom = [r for r in rows if r['source']=='human' and not r['default']]
    return {kind: {mode:cohort([r for r in custom if (r['style']=='policy') == policy
                                and (mode=='all' or r['mode']==mode)])
                   for mode in ('all','cap5','cap3','cap0','open')}
            for kind,policy in [('policy', True), ('special', False)]}


def comparison(states, active, origin):
    """Match the latest panel against the imported policy, never mix fresh layouts."""
    rows = [(district, row) for district in active for row in states[district].get('panel', [])]
    latest = max((r['at'] for _,r in rows), default=origin)
    if latest == origin:
        return []
    def panel(at):
        return {(d,r['kind'],r['board'],m,r['seeds'][m]): v
                for d,r in rows if r['at']==at for m,v in r['results'].items()}
    a,b = panel(origin),panel(latest)
    out = {}
    for key in sorted(a.keys() & b.keys()):
        d,kind,board,mode,seed = key
        bucket = out.setdefault((kind,mode),dict(kind=kind,mode=mode,at=latest,n=0,
            before=0,after=0,gained=0,lost=0))
        x,y = a[key]['clears'],b[key]['clears']
        bucket['n'] += 1
        bucket['before'] += x
        bucket['after'] += y
        bucket['gained'] += int(y>x)
        bucket['lost'] += int(y<x)
    return list(out.values())


def paired(scores, wins):
    """One signed PPO target per episode. Comparisons never cross tasks."""
    if len(scores) != 2*len(wins):
        raise ValueError('each task needs two episodes')
    out=[]
    for i, prior in enumerate(wins):
        a,b=scores[2*i:2*i+2]
        margin=reward(a)-reward(b)
        if margin:
            v=.5*margin
        elif reward(a) or prior>=3:
            v=0.
        else:
            # Progress toward the first clear. HP cannot win a failed comparison.
            v=(.25/(1+prior))*(int(a[:2]>b[:2])-int(b[:2]>a[:2]))
        out.extend((v,-v))
    return out


def previous_wins(state, board, mode, style):
    # Only verified wins of this exact style in this district count.
    return state.get('lifetime',{}).get('/'.join((board,mode,style)),[0,0,0])[2]


def health(states,active):
    ds=sorted((x for d in active for x in states[d].get('diagnostics',[])),
              key=lambda x:x['at'])[-16:]
    n=sum(x['n'] for x in ds)
    wins=sum(x['positives'] for x in ds)
    return dict(n=n,clears=wins,progress=sum(x.get('progress',0) for x in ds),
                alert=n>=256 and wins==0,
                unitH=sum(x['unitH'] for x in ds)/len(ds) if ds else None)
