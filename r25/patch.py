"""Offline candidate only. Apply to a clean unpacked R25 trainer directory."""
from pathlib import Path
import hashlib
import sys


def patch(root):
    path = root/'rl/train.py'
    src = path.read_text()
    if hashlib.sha256(src.encode()).hexdigest() != 'dd43cf915b8e85ec73253af07236ca5d56bebc923c653ac0dc2a56e6c396e3ae':
        raise ValueError('Expected unmodified R25 train.py')

    def span(left, right, replacement):
        nonlocal src
        i = src.index(left)
        src = src[:i] + replacement + src[src.index(right, i):]

    span('                    blocked=set()', '                    streak=0',
         '                    from rl.refusals import Refusals\n                    refusals=Refusals()\n')
    span('                        zone_key = ', '                        legal=',
         '                        jumps=getattr(b, "_jumps", ())\n                        refusals.mask(x[0], b.tick)\n')
    span('                            if not spell[c]:\n                                blocked.add',
         '                            hidden=prior_hidden',
         '                            refusals.record(now,card,u,y,dx,dy,spell[c],jumps)\n')
    src = src.replace('                            blocked.clear()\n', '').replace(
        '                        blocked.clear()\n', '').replace('len(blocked)', 'len(refusals.until)')
    src = src.replace('len(zone_key[1])', 'len(jumps)').replace('len(zone_key[0])', 'len(b.hp)')
    src = src.replace('trace.append(dict(recipe=recipe,', 'trace.append(dict(refusals=refusals.events,recipe=recipe,')
    src = src.replace("            row['constrained']=rec", """            if rec['reactions'].get('dropRefused'):
                row['refusals']=[w['refusals'] for w in rec['trace']]
                write(slug+'/last_refusal.json',dict(layout=board,seed=rec['seed'],trace=rec['trace'],step=step))
            row['constrained']=rec""")
    assert 'blocked.clear()' not in src and 'zone_key' not in src
    compile(src, str(path), 'exec')
    for dest in ('rl/refusals.py', 'tests/rl/test_refusals.py'):
        (root/dest).write_bytes(Path(__file__).with_name(Path(dest).name).read_bytes())
    path.write_text(src)


if __name__ == '__main__':
    patch(Path(sys.argv[1]))
