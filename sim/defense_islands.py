"""Persistent defense lineages. Geometry only affects proposals, never fitness."""
import base_genome as genome
import layout


STYLES = ("rear", "clusters", "flank", "mixed")
PATIENCE = {1: 24, 2: 12}


def quarry_seed(rng, base, cfg, style=None):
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
    style = style or rng.choice(STYLES)
    axis = rng.randrange(12, 38)
    cells = [(x, y) for y, row in enumerate(grid.cells)
             for x, cell in enumerate(row) if cell == "grass"]
    anchors = rng.sample([xy for xy in cells if xy[0] < 23], rng.randint(2, 4))
    def distance(xy):
        return min(abs(xy[0]-a) + abs(xy[1]-b) for a, b in anchors)

    if style == "clusters":
        cells.sort(key=lambda xy: distance(xy) + rng.random()*8)
    elif style == "flank":
        axis = rng.choice((0, layout.SIZE-1))
        cells.sort(key=lambda xy: xy[0] + .65*abs(xy[1]-axis) + rng.random()*10)
    elif style == "mixed":
        core.extend(front)
        front.clear()
        rng.shuffle(core)
        cells.sort(key=lambda xy: xy[0] + rng.random()*30)
    else:
        cells.sort(key=lambda xy: xy[0] + .25*abs(xy[1]-axis) + rng.random()*9)

    # Reserve space around footprints only while seeding buildings.
    # Neither walls nor traps consume this spacing budget.
    reserved = set()
    wider = rng.uniform(.1, .6)
    approach = rng.randrange(21, 26)
    offsets = [rng.randint(-3, 3) for _ in range(0, layout.SIZE, 6)]
    for group in (core, front, walls, traps):
        if group is front:
            depth = approach + (6 if style == "rear" else rng.randint(-9, 8))
            cells.sort(key=lambda xy: abs(xy[0]-depth) + rng.random()*10)
        elif group is walls:
            if style == "clusters":
                radius = rng.randint(6, 12)
                cells.sort(key=lambda xy: abs(distance(xy)-radius))
            elif style == "mixed":
                # Free segments use both axes, independent of building density.
                if not genome.lay_walls(rng, grid, walls, cfg["random_base"]):
                    return None
                continue
            elif style == "flank":
                cells.sort(key=lambda xy: abs(xy[0]+abs(xy[1]-axis)*.45-approach-6))
            else:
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


def schedule(state, rng, size):
    """Reserve all restarts. Every second turn lets a productive line try twice."""
    age = state.get("defense_island_age", 0)
    stalls = state.get("line_stalls", [0]*size)
    resets = {i for i, limit in PATIENCE.items() if not age or stalls[i] >= limit}
    slots = list(range(size))
    if age % 2 and size == 3 and not resets:
        progress = state.get("line_progress", [0]*size)
        slots[age//2 % size] = rng.choices(range(size), [1+4*v for v in progress])[0]
    return slots, resets


def propose(search, parents, rng, age, local, slots, resets):
    for i in slots:
        base = parents[i]
        if i == 1 and i in resets:
            style = rng.choice(STYLES)
            yield quarry_seed(rng, base, search.cfg, style), style
        elif i == 2 and i in resets:
            yield genome.random_base(rng, base, search.cfg), None
        elif i == 2 and age % 4 == 0:
            yield genome.crossover(rng, base, rng.choice(parents[:2]), search.cfg), None
        elif i == 2:
            yield genome.mutate(rng, base, 12, 8, search.cfg), None
        else:
            yield local(base)


def survivors(records, children, winner, resets, rng, rank, state):
    """Count failed search turns separately. Unscheduled lines keep their clocks."""
    keep = [winner["base"]]
    stalls = list(state.get("line_stalls", [0]*len(children)))
    progress = list(state.get("line_progress", [0]*len(children)))
    for i, trials in enumerate(children):
        parent = records[i]
        pick = parent
        if trials:
            candidate = min((records[j] for j in trials if j is not None), key=rank, default=None)
            improved = candidate is not None and rank(candidate) < rank(parent)
            restart = i in resets and candidate is not None
            stalls[i] = 0 if improved or restart else stalls[i]+1
            progress[i] = 0 if restart else .8*progress[i] + .2*improved
            if candidate is not None and (restart or improved or (i == 2 and rng.random() < .25)):
                pick = candidate
        if i:
            keep.append(pick["base"])
    state.update(line_stalls=stalls, line_progress=progress)
    return keep
