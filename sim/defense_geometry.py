"""Proposal operators only. No geometry bonuses in battle selection."""
import base_genome as g
import layout

WALLS = ("single", "split", "join", "turn", "boundary")
GROUPS = ("rotate", "rebuild")


def mutate(search, base, rng, op):
    district, source, _ = layout.board_of(base)
    walls = [i for i, obj in enumerate(source) if obj["key"] == "Wall"]
    traps = [i for i, obj in enumerate(source) if g.catalog()[obj["key"]]["kind"] == "trap"]
    solid = sorted(set(range(len(source))) - set(walls) - set(traps))
    if (op in WALLS and not walls) or (op == "trap" and not traps) or not solid:
        return None
    cells = search.cells(base) if op == "boundary" else set()
    if op == "boundary":
        # Deployment strips themselves may be unbuildable. Try the nearest grass.
        grid = g.Grid(district, source)
        border = set()
        for x, y in cells:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                neighbor = (x + dx, y + dy)
                if neighbor not in cells:
                    border.update(((x, y), neighbor))
        edge = sorted(cell for cell in border if grid.fits(walls[0], *cell))
        if not edge:
            return None
    for _ in range(search.cfg["base_mutation"]["tries"]):
        items = [dict(obj) for obj in source]
        grid = g.Grid(district, items)

        def pos(i):
            return items[i]["x"], items[i]["y"]

        def place(i, x, y):
            if not grid.fits(i, x, y):
                return False
            grid.put(i, x, y)
            return True

        if op in GROUPS:
            x, y = pos(rng.choice(solid))
            radius = rng.randint(4, 10)
            group = [i for i, obj in enumerate(items)
                     if max(abs(obj["x"]-x), abs(obj["y"]-y)) <= radius]
            if len(group) < 2:
                continue
            for i in group:
                grid.lift(i)
            if op == "rotate":
                # Rotate footprints about the anchor without changing building orientation.
                if not all(place(i, x+y-pos(i)[1]-grid.size(i)[1]+1, y+pos(i)[0]-x) for i in group):
                    continue
            else:
                group.sort(key=lambda i: -len(grid.footprint(i, 0, 0)))
                def refill(i):
                    return any(place(i, x+rng.randint(-radius, radius), y+rng.randint(-radius, radius))
                               for _ in range(100))
                if not all(refill(i) for i in group):
                    continue
        elif op == "trap":
            i = rng.choice(traps)
            modes = layout.MODES.get(items[i]["key"])
            if modes and rng.random() < .4:
                items[i]["mode"] = rng.choice([m for m in modes if m != items[i].get("mode")])
            else:
                grid.lift(i)
                if not g.scatter(rng, grid, i):
                    continue
        else:
            i = rng.choice(walls)
            x, y = pos(i)
            if op == "turn":
                run, _ = g.wall_run(grid, i)
                if len(run) < 2:
                    continue
                for j in run:
                    grid.lift(j)
                if not all(place(j, x+y-pos(j)[1], y+pos(j)[0]-x) for j in run):
                    continue
            else:
                def wall(a, b):
                    return grid.taken.get((a,b)) in wall_ids

                wall_ids = set(walls)
                def gap(a, b):
                    return ((wall(a-1,b) and wall(a+1,b)) or
                            (wall(a,b-1) and wall(a,b+1)))

                if op == "split" and not gap(x,y):
                    continue
                grid.lift(i)
                if op == "join":
                    options = [(a+dx,b+dy) for (a,b), j in grid.taken.items() if j in wall_ids
                               for dx,dy in ((1,0),(0,1)) if gap(a+dx,b+dy)
                               and grid.fits(i,a+dx,b+dy) and (a+dx,b+dy) != (x,y)]
                    if not options:
                        return None
                    grid.put(i, *rng.choice(options))
                elif op == "boundary":
                    if not place(i, *rng.choice(edge)):
                        continue
                elif not g.scatter(rng, grid, i):
                    continue
        if items != source:
            child = g.finish(base, items, district, search.cfg)
            if child:
                return child
    return None
