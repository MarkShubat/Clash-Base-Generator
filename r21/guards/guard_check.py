"""Native integration checks. No net, optimizer, training folders or Drive access."""

from rl.engine.capital import Drop


def dragons(engine):
    district = "DragonCliffDistrict"
    items = [
        dict(key=k, x=x, y=y, level=5)
        for k, x, y in [
            ("Super Dragon Post", 40, 26),
            ("District Hall", 20, 22),
            ("Air Defense", 36, 26),
            ("Air Defense", 37, 22),
        ]
    ]
    board = dict(kind="capital", board=dict(id=district, items=items))
    for card, n, hp, post in [
        ("Super Barbarian", 1, 700000, 856),
        ("InfernoDragon", 1, 694880, 1297.6),
        ("Super Barbarian", 3, 700000, 0),
        ("InfernoDragon", 3, 0, 1174.72),
    ]:
        state = None
        for wave in range(2):
            drops = (
                [Drop("Super Barbarian", 49, 28)] if wave else [Drop(card, 49, 28)] * n
            )
            recipe = dict(
                district=district,
                orders=[dict(**vars(o), at=i) for i, o in enumerate(drops)],
            )
            with engine.session(board, recipe, 300000 + wave, state) as battle:
                battle.worker.delta = True
                battle.step(1)
                battle.step(20, drops)
                if wave:
                    actual = [
                        r[4]
                        for r in battle.snapshot["actorFrame"][1]
                        if r[1] == 76000035
                    ]
                    assert actual == ([hp] if hp else []), (card, n, hp, actual)
                    assert battle.hp.get(0, 0) == post
                if not battle.done:
                    battle.step(engine.end)
                state = battle.result()
                if not wave:
                    assert (
                        state["guards"][0]["hp"] == hp and state["remaining"][0] == post
                    ), state
                elif not hp:
                    assert state["percent"] == 100, state
                elif not post:
                    assert state["percent"] < 100 and state["remaining"][0] == 0, state


def verify(e):
    from rl import terrain
    from rl.engine.capital import Drop

    for slug, d in terrain.IDS.items():
        base = terrain.base(slug)
        assert terrain.valid(slug, base), slug
        for seed in (300000, 304812, 372451):
            state = None
            for wave in range(2):
                recipe = dict(
                    district=d, orders=[dict(card="Super Barbarian", x=48, y=27, at=0)]
                )
                with e.session(base, recipe, seed, state) as a:
                    a.worker.delta = True
                    cell = sorted(a.reachable())[0]
                    a.step(1)
                    a.step(90, [Drop("Super Barbarian", *cell)])
                    if not a.done:
                        a.step(e.end)
                    state = a.result()
        print(slug, len(state["guards"]))


def controlled(e):
    from rl import terrain
    from rl.engine.capital import Drop
    from rl.engine.guards import slots

    for slug in ("barbarian_camp", "wizard_valley", "dragon_cliffs"):
        base = terrain.base(slug)
        items = terrain.items(base)
        recipe = dict(
            district=terrain.IDS[slug],
            orders=[dict(card="Super Giant", x=48, y=27, at=0)],
        )
        for broken in (0, 1):
            for mask in range(4 if slug == "barbarian_camp" else 2):
                with e.session(base, recipe, 300000) as a:
                    state = dict(
                        remaining=e.rules.district_remaining(
                            e.cat["modes"]["capital"], items, a.hp, set()
                        ),
                        carry=[],
                        guards=[],
                    )
                for j, slot in enumerate(slots(items)):
                    if broken:
                        state["remaining"][slot["id"] - 500000000] = 0
                    hp = 123450 + j if mask & (1 if slot["tick"] == 4 else 2) else 0
                    state["guards"].append(dict(slot, hp=hp))
                with e.session(base, recipe, 300000, state) as a:
                    a.worker.delta = True
                    a.step(90)
                    seen = sorted(
                        r[4]
                        for r in a.snapshot["actorFrame"][1]
                        if r[1] == slot["type"]
                    )
                    expect = sorted(g["hp"] for g in state["guards"] if g["hp"])
                    print(slug, broken, mask, seen)
                    assert seen == expect, (expect, seen)
                    assert all(
                        (g["id"] - 500000000 in a.hp) == (not broken)
                        for g in state["guards"]
                    )


def main():
    import sys, os
    from pathlib import Path

    repo = Path(os.environ["ENGINE"])
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [
        str(root / "sim"),
        str(repo / "tools/village-viewer"),
        str(repo / "tools/clash-replay"),
    ]
    import two_attacks as t
    import serve
    from linux_runtime import local_worker_command
    from composition_library import local_catalogues
    from rl.engine import CapitalEngine

    library = local_catalogues(t.attack.NoPortraits())["capital"]
    t.attack.allow_fractions(serve.native_trial)
    with serve.ReplayPool(1, worker_command=local_worker_command()) as pool:
        engine = CapitalEngine(serve, pool, library, interval=True)
        dragons(engine)
        controlled(engine)
        verify(engine)
    print("R21.3 · guards OK")


if __name__ == "__main__":
    main()
