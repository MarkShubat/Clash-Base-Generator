"""Native two-wave regression for the pinned 19.32.4 bridge."""
from rl.engine import Drop


def verify_teslas(engine):
    district = 'GoblinMinesDistrict'
    items = [dict(key='District Hall', x=35, y=26, level=4),
             dict(key='Mega Tesla', x=39, y=7, level=4)]
    doc = dict(kind='capital', board=dict(id=district, items=items))
    card = 'Super Barbarian'
    recipe = dict(district=district, orders=[dict(card=card, x=48, y=27, at=0)])
    cells = {(x,y) for x in (39,40) for y in (7,8)}
    for start, hp, pct in [(43,1040,0), (48,2400,50)]:
        with engine.session(doc, recipe, 300004) as first:
            assert first.try_drop(Drop(card,start,7)) is not None
            if not first.done:
                first.step(first.end)
            state = first.result()
            assert state['percent'] == pct and state['remaining'][1] == hp
        with engine.session(doc, recipe, 300004, state) as second:
            assert second.hp[1] == hp
            if hp < 2400:
                assert second.revealed == {1} and cells.isdisjoint(second.reachable())
                assert second.try_drop(Drop(card,40,7)) is None
                assert second.inventory[card] == 1 and second.tick == 1
            else:
                assert not second.revealed and cells <= second.reachable()
                assert second.try_drop(Drop(card,40,7)) is not None

    # 2/5 down on entry. Losing the hall crosses 50% while the wave shows 34%.
    items.extend(dict(key='Cannon',level=1,x=x,y=y) for x,y in [(36,35),(18,28),(14,22)])
    recipe['orders'][0]['card'] = 'Super PEKKA'
    for third in (1250,0):
        state = dict(remaining=[9000,2400,third,0,0],carry=[],guards=[])
        with engine.session(doc, recipe, 300004, state) as second:
            assert bool(second.revealed) == (third == 0)
            assert second.try_drop(Drop('Super PEKKA',48,27)) is not None
            second.step(1001)
            assert second.snapshot['destruction'] == (34 if third else 50)
            assert second.revealed == {1} and cells.isdisjoint(second.reachable())
            if not second.done:
                second.step(second.end)
            assert second.result()['percent'] == 100
