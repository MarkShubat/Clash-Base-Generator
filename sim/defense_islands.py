"""Persistent defense lineages. Geometry only affects proposals, never fitness."""
import base_genome as genome
import layout


def quarry_seed(rng, base, cfg):
    district, source, _ = layout.board_of(base)
    if district != "GolemQuarryDistrict":
        return genome.random_base(rng, base, cfg)
    # In board coordinates the deployment zone is at x >= 43.
    items = [dict(obj) for obj in source]
    for obj in items:
        del obj["x"], obj["y"]
    grid = genome.Grid(district, items)
    houses = {"Slanted House", "Small Hut", "Wooden House"}
    walls = [i for i, obj in enumerate(items) if obj["key"] == "Wall"]
    front = [i for i, obj in enumerate(items) if obj["key"] in houses]
    traps = [i for i, obj in enumerate(items) if obj["key"] in layout.MODES
             or obj["key"] == "Zap Trap"]
    core = [i for i in range(len(items)) if i not in walls + front + traps]
    rng.shuffle(core)
    axis = rng.randrange(12, 38)
    cells = [(x, y) for y, row in enumerate(grid.cells)
             for x, cell in enumerate(row) if cell == "grass"]
    cells.sort(key=lambda xy: xy[0] + .25 * abs(xy[1]-axis) + rng.random()*9)

    # Reserve space around footprints only while seeding buildings.
    # Neither walls nor traps consume this spacing budget.
    reserved = set()
    wider = rng.uniform(.1, .6)
    approach = rng.randrange(21, 26)
    offsets = [rng.randint(-3, 3) for _ in range(0, layout.SIZE, 6)]
    for group in (core, front, walls, traps):
        if group is front:
            cells.sort(key=lambda xy: abs(xy[0]-approach-6) + rng.random()*7)
        elif group is walls:
            cells.sort(key=lambda xy: (abs(xy[0]-approach-offsets[xy[1]//6]), xy[1]))
        elif group is traps:
            cells.sort(key=lambda xy: abs(xy[0]-approach) + rng.random()*16)
        building = group is core or group is front
        for i in sorted(group, key=lambda j: -len(grid.footprint(j, 0, 0))):
            for x, y in cells:
                if building and (x, y) in reserved:
                    continue
                if not grid.fits(i, x, y):
                    continue
                if building:
                    if not reserved.isdisjoint(grid.footprint(i, x, y)):
                        continue
                    gap = 2 if rng.random() < wider else 1
                    w, h = grid.size(i)
                    reserved.update((a, b) for a in range(x-gap, x+w+gap)
                                    for b in range(y-gap, y+h+gap))
                grid.put(i, x, y)
                break
            else:
                return None
    return genome.finish(base, items, district, cfg)


def propose(search, parents, rng, age, local):
    """One proposal per slot, including periodic fresh starts and migration."""
    for i, base in enumerate(parents):
        if i == 1 and age % 24 == 0:
            child = quarry_seed(rng, base, search.cfg)
        elif i == 2 and age % 12 == 0:
            child = genome.random_base(rng, base, search.cfg)
        elif i == 2 and age % 4 == 0:
            child = genome.crossover(rng, base, rng.choice(parents[:2]), search.cfg)
        elif i == 2:
            child = genome.mutate(rng, base, 12, 8, search.cfg)
        else:
            child, op = local(base)
            yield child, op
            continue
        yield child, None


def survivors(records, children, winner, age, rng, rank):
    keep = [winner["base"]]
    for i in range(1, len(children)):
        parent, child = records[i], children[i]
        pick = parent
        if child is not None:
            candidate = records[child]
            restart = (i == 1 and age % 24 == 0) or (i == 2 and age % 12 == 0)
            if not any(p["rejected"] for p in candidate["profile"].values()):
                if restart or rank(candidate) < rank(parent) or (i == 2 and rng.random() < .25):
                    pick = candidate
        keep.append(pick["base"])
    return keep
