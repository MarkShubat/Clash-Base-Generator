"""Compare unpacked R24.1 and R25 on the same prepared runtime, without training."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import json
import sys


def audit(engine, old_zone, hall, layout, drop):
    cat = engine.cat
    tested = added = 0
    for path in sorted(hall.rglob('*.json')):
        doc = json.loads(path.read_bytes())
        board = layout.engine_board(doc)['board']
        district = board['id']
        old = old_zone.reachable(cat, board)
        new = engine.zone.reachable(cat, board)
        assert old <= new, path
        delta = new - old
        card = 'Super Barbarian'
        recipe = dict(district=district, orders=[dict(card=card,x=48,y=27,at=0)])
        for xy in sorted(delta):
            with engine.session(doc,recipe,300004) as battle:
                assert battle.reachable() == new, path
                if battle.try_drop(drop(card,*xy)) is None:
                    raise AssertionError((path,xy))
        if delta:
            print(path.parent.name,path.name,len(old),len(new),flush=True)
        added += len(delta)
        tested += 1
    print('layouts',tested,'new accepted cells',added)


def probe_hidden(engine, drop):
    """Compare identical commands on the same terrain with and without a Tesla."""
    card = 'Super Barbarian'
    district = 'GoblinMinesDistrict'
    recipe = dict(district=district, orders=[dict(card=card, x=48, y=27, at=i) for i in range(2)])
    cells = {(x, y) for x in (39, 40) for y in (7, 8)}
    for hidden in (False, True):
        items = [dict(key='District Hall', x=35, y=26, level=4)]
        if hidden:
            items.append(dict(key='Mega Tesla', x=39, y=7, level=4))
        doc = dict(kind='capital', board=dict(id=district, items=items))
        for start in (None, 48, 43):
            for offset in (0, -0.5, 255/512):
                failures = set()
                for x, y in sorted(cells | {(38, 7), (41, 7)}):
                    with engine.session(doc, recipe, 300004) as battle:
                        if start:
                            assert battle.try_drop(drop(card, start, 7)) is not None
                            battle.step(30)
                        assert (x, y) in battle.reachable()
                        if battle.try_drop(drop(card, x+offset, y+offset)) is None:
                            failures.add((x, y))
                expected = set()
                if hidden:
                    expected = cells if start == 43 else ({(40, 8)} if offset == -0.5 else {(39, 7)})
                assert failures == expected, (hidden, start, offset, failures)
    print('Tesla probe OK')


def main():
    import os
    trainer, old_file, hall = map(Path,sys.argv[1:])
    tools = Path(os.environ['ENGINE'])/'tools'
    sys.path[:0] = [str(trainer),str(trainer/'sim'),str(trainer/'tools'),
                    str(tools/'village-viewer'),str(tools/'clash-replay')]
    import layout
    import serve
    import two_attacks as t
    from linux_runtime import local_worker_command
    from composition_library import local_catalogues
    from rl.engine import CapitalEngine,Drop
    spec = spec_from_file_location('old_zone', old_file)
    old_zone = module_from_spec(spec)
    spec.loader.exec_module(old_zone)
    library = local_catalogues(t.attack.NoPortraits())['capital']
    t.attack.allow_fractions(serve.native_trial)
    with serve.ReplayPool(1,worker_command=local_worker_command()) as pool:
        engine = CapitalEngine(serve,pool,library,interval=True)
        probe_hidden(engine, Drop)
        audit(engine,old_zone,hall,layout,Drop)


if __name__ == '__main__':
    main()
