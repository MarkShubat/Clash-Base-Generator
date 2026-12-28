"""Regression at the two last legal deployment ticks, with and without an opener."""
from collections import Counter

import numpy as np

from rl.engine import Drop
from rl.reactive import Observer
from rl.timing import advance,wait_allowed,wait_until


def verify_clock(engine):
    district='GoblinMinesDistrict'
    doc=dict(kind='capital',board=dict(id=district,items=[
        dict(key='District Hall',x=35,y=26,level=4),
        dict(key='Mega Tesla',x=39,y=7,level=4)]))
    card='Super Barbarian'
    recipe=dict(district=district,orders=[dict(card=card,x=48,y=27,at=i) for i in range(2)])
    for opener in (True,False):
        with engine.session(doc,recipe,300004) as battle:
            battle.worker.delta=True
            stats=Counter()
            Observer(np.zeros((50,50)),stats).start(battle)
            if opener:
                if battle.try_drop(Drop(card,48,27)) is None:
                    raise AssertionError("Clock regression: refused legal drop")
            while wait_allowed(battle,battle.inventory[card]):
                battle.observer.events.clear()
                tick=battle.tick
                advance(battle,wait_until(battle,battle.inventory[card],665),stats,hold=True)
                assert battle.tick>tick
            assert battle.tick==battle.end-battle.inventory[card]
            while battle.inventory[card]:
                if battle.try_drop(Drop(card,48,27)) is None:
                    raise AssertionError("Clock regression: refused legal drop")
            assert battle.sent[-1][0]==battle.end-1 and battle.tick==battle.end
