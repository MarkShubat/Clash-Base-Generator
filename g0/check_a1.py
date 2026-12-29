"""Run beside coverage_a1.py with the pilot boards as arguments."""
import sys
import numpy as np
import json
from pathlib import Path
from coverage_a1 import maps, stats, reach, measure, t

bow = stats('buildings','Blast Bow',5)
rocket = stats('buildings','Rocket Artillery',5)
assert (bow['AttackRange'],bow['MinAttackRange'],bow['DPS']) == ('1400','350','230')
assert stats('spells','Blast Bow Strike',5)['ConeAngle'] == '90'
assert stats('projectiles',bow['Projectile'],1)['HitSpell'] == 'Blast Bow Strike'
assert not reach(.5,.5,bow)[0,3] and reach(.5,.5,bow)[0,14]
assert not reach(.5,.5,bow)[0,15]
assert np.flatnonzero(reach(.5,.5,rocket)[0]).tolist() == list(range(3,13))
seen = set()
for path in sys.argv[1:]:
    b = json.loads(Path(path).read_bytes())
    slug = {v:k for k,v in t.IDS.items()}[b['board']['id']]
    ident = t.ident(b)[:12]
    assert ident not in seen and t.valid(slug,b)
    seen.add(ident)
    l,s = maps(b,slug)
    r = measure(l,s)
    assert not (l['built'] & l['walls']).any()
    assert all(v.shape == (50,50) and np.isfinite(v).all() for v in l.values())
    for m in ('ground_', 'air_'):
        assert (l[m+'heavy'] == l['Blast Bow'] + l['Rocket Artillery']).all()
        assert (l[m+'10'] >= l[m+'5']).all() and (l[m+'5'] >= l[m+'3']).all()
        assert (l[m+'splash'] >= l[m+'heavy']).all()
    if ident == '417ce44b8f28':
        assert (r['def_2_n'],r['def_2_zero'],r['def_2_thin']) == (383,1,39)
        assert r['ground_splash_2_largest'] == 68
        assert r['ground_splash_2_box'] == [31,6,38,35]
        assert r['def_loss'] == (20,'Blast Bow',21,12)
        assert not l['ground_splash'][32,31]
print('OK', len(seen))
