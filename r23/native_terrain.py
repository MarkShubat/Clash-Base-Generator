"""Run verify on a dedicated, single-threaded R23 engine."""
from unittest.mock import patch
from rl.engine import Drop


def verify(engine):
    district = 'DragonCliffDistrict'
    unit = 'Super Barbarian'
    recipe = dict(district=district, orders=[
        dict(card=c, x=49, y=22, at=i) for i,c in enumerate(['Jump','Jump',unit])])
    engine.zone_cache = 'verify'
    for kind,width in [(12,1),(70,1),(12,2),(1,1),(70,2),(12,3)]:
        obstacles = [dict(x=x,y=y,type=kind) for x in range(45,45+width) for y in range(50)]
        with patch.object(engine.rules.layout, 'district_obstacles', return_value=obstacles):
            for blocked in (False,True):
                items = [dict(key='District Hall', x=10, y=10, level=5)]
                if blocked:
                    items.append(dict(key='Cannon', x=41, y=21, level=5))
                base = dict(kind='capital',board=dict(id=district,items=items))
                for x in (44,45):
                    with engine.session(base,recipe,12345) as b:
                        assert (x,22) not in b.reachable()
                        b.step(150,[Drop('Jump',45,22)])
                        expected = kind != 1 and not blocked and x == 44
                        accepted = b.try_drop(Drop(unit,x,22)) is not None
                        assert accepted == expected, (kind,width,blocked,x)
                        assert ((x,22) in b.reachable()) == expected
    items = [dict(key='District Hall', x=10, y=10, level=5)]
    items.extend(dict(key='Wall',x=x,y=y,level=5) for x in (35,45) for y in range(50))
    base = dict(kind='capital',board=dict(id=district,items=items))
    with patch.object(engine.rules.layout, 'district_obstacles', return_value=[]):
        for count in (1,2):
            with engine.session(base,recipe,12345) as b:
                b.step(150,[Drop('Jump',x,22) for x in (45,35)[:count]])
                assert len(b._jumps) == count
                assert ((34,22) in b.reachable()) == (count == 2)
                assert (b.try_drop(Drop(unit,34,22)) is not None) == (count == 2)
