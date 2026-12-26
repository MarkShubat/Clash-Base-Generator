"""Native regression for wave-two survivors and deployment masks."""
from rl.engine import Drop
from rl.engine.guards import POSTS, SPEAR, slots


def verify_returns(engine):
    # Keep the same terrain and vary only the source and whether it survived.
    district = "DragonCliffDistrict"
    troop = "Super Barbarian"
    recipe = dict(district=district, orders=[dict(card=troop, x=47, y=15, at=0)])
    last = [47*512+256, 15*512+256]
    for name in (*POSTS, "Goblin Thrower"):
        goblin = name == "Goblin Thrower"
        kind = SPEAR if goblin else POSTS[name][0]
        hp = 1000 if goblin else 10000
        items = [dict(key="District Hall", x=10, y=10, level=5),
                 dict(key=name, x=30, y=25, level=1)]
        board = dict(kind="capital", board=dict(id=district, items=items))
        with engine.session(board, recipe, 12345) as b:
            full = [b.hp[0], b.hp[1]]
        for intact in (False, True):
            guards = [dict(s, hp=0 if i else hp, last=last)
                      for i, s in enumerate(slots(items))]
            state = dict(remaining=full if intact else [full[0], 0], carry=[], guards=guards)
            if goblin:
                state.update(throwers=[dict(id=500000001, ammo=0)] if intact else [],
                             goblins=[dict(x=last[0], y=last[1], hp=hp, level=1)])
            free = goblin or not intact
            for tick in (2, 172, 3200):
                with engine.session(board, recipe, 12345, state) as b:
                    if tick >= 4:
                        b.step(4)
                        origin = last if free else [guards[0]["x"], guards[0]["y"]]
                        def positions():
                            return [r[2:5] for r in b.snapshot["actorFrame"][1]
                                    if r[1] == kind and r[4]]
                        assert positions() == [[*origin, hp]], (name, intact, positions())
                    b.step(tick)
                    if tick >= 4:
                        (x, y, actual), = positions()
                        assert actual == hp
                        assert max(abs(x-origin[0]), abs(y-origin[1])) <= (128 if free else 2048)
                    assert (47, 15) in b.reachable()
                    assert b.try_drop(Drop(troop, 47, 15)) is not None, (name, intact, tick)
    # No fallback to the ruins when a checkpoint is incomplete.
    missing = dict(state, guards=[])
    items[1]["key"] = "Super Dragon Post"
    missing.update(remaining=[full[0], 0], guards=[dict(next(slots(items)), hp=10000)])
    try:
        with engine.session(board, recipe, 12345, missing):
            raise AssertionError("Missing last coordinates silently accepted")
    except ValueError as exc:
        assert "final coordinates" in str(exc)
