"""Call verify(engine) with an isolated R23 CapitalEngine."""
from rl.engine import Drop
from rl.train import terrain_image
from rl.perf import terrain
import numpy as np


def verify(engine):
    district = 'DragonCliffDistrict'
    items = [dict(key='Wall', x=46, y=y, level=5) for y in range(50)]
    items.append(dict(key='District Hall', x=10, y=10, level=5))
    items.append(dict(key="Cannon", x=39, y=14, level=5))
    board = dict(kind='capital', board=dict(id=district, items=items))
    unit = 'Super Barbarian'
    recipe = dict(district=district, orders=[
        dict(card=c, x=49, y=22, at=i) for i,c in enumerate(['Jump', unit, unit])])
    for mode in ('off','on','verify'):
        engine.zone_cache = mode
        engine.incremental = True
        for x, dest, expected in [(42,45,False),(42+1/512,45,True),(46,46,False),(46,45,True)]:
            state = None
            for wave in range(2):
                with engine.session(board, recipe, 12345, state) as b:
                    b.step(1, [] if wave else [Drop('Jump', x, 15)])
                    assert (45,15) not in b.reachable()
                    np.testing.assert_array_equal(terrain(b), terrain_image(b))
                    b.step(100)
                    np.testing.assert_array_equal(terrain(b), terrain_image(b))
                    assert ((dest,15) in b.reachable()) == expected
                    assert (b.try_drop(Drop(unit,dest,15)) is not None) == expected
                    if not wave:
                        b.step(engine.end)
                        state = b.result()
