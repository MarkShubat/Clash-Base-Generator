"""Persistent defense lineages. Geometry only affects proposals, never fitness."""
import base_genome as genome
import layout
import defense_geometry as geometry

LINES = ("elite", "meta", "explore", "walls", "chaos", "local")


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
    traps = [i for i, obj in enumerate(items) if genome.catalog()[obj["key"]]["kind"] == "trap"]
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
    for i in traps:
        if items[i]["key"] in layout.MODES:
            items[i]["mode"] = rng.choice(layout.MODES[items[i]["key"]])
    return genome.finish(base, items, district, cfg)


def schedule(state, rng, size, active=None):
    """Reserve all restarts. Every second turn lets a productive line try twice."""
    age = state.get("defense_island_age", 0)
    stalls = state.get("line_stalls", [0]*size)
    slots = list(range(size)) if active is None else active.copy()
    resets = {i for i in slots if i in PATIENCE and (not age or stalls[i] >= PATIENCE[i])}
    if age % 2 and len(slots) == 3 and not resets:
        progress = state.get("line_progress", [0]*size)
        replace = age//2 % size if active is None else 2
        slots[replace] = rng.choices(slots, [1+4*progress[i] for i in slots])[0]
    return slots, resets


def activate(state, rng):
    """Keep three active parents and three trials, including on legacy checkpoints."""
    parents = state["bases"] + state.get("reserve_bases", [state["bases"][0]] * 3)
    for key in ("line_stalls", "line_progress"):
        values = state.get(key, [])
        state[key] = values + [0] * (len(LINES) - len(values))
    age = state.get("defense_island_age", 0)
    # One guaranteed turn per specialist every five steps; second slot is adaptive.
    first = 1 + age % (len(LINES)-1)
    others = [i for i in range(1, len(LINES)) if i != first]
    second = rng.choices(others, [1+4*state["line_progress"][i] for i in others])[0] if age else 2
    active = [0, first, second]
    slots, resets = schedule(state, rng, len(LINES), active)
    return parents, active, slots, resets


def broad_trial(search, parents, i, rng, stalls, guided=None):
    # Independent per scheduled slot. Retain a majority of specialist trials.
    roll = rng.random()
    major = .15 + .15 * min(stalls / 10, 1)
    if roll < major:
        child = geometry.mutate(search, parents[i], rng, "major")
        if child:
            return child, "major"
    elif roll < major + .15:
        donors = [j for j, base in enumerate(parents) if base != parents[i]]
        rng.shuffle(donors)
        for j in donors:
            child = genome.crossover(rng, parents[i], parents[j], search.proposal_cfg)
            if child:
                return child, "cross_" + LINES[j]
    elif guided and i != 4:
        return guided(parents[i], roll - major - .15)
    return None


def propose(search, parents, rng, age, local, slots, resets, stalls=None, guided=None):
    for i in slots:
        base = parents[i]
        if i not in resets:
            trial = broad_trial(search, parents, i, rng, stalls[i] if stalls else 0, guided)
            if trial:
                yield trial
                continue
        if i == 3:
            candidates = list(geometry.WALLS)
            rng.shuffle(candidates)
            for op in candidates:
                child = geometry.mutate(search, base, rng, op)
                if child:
                    yield child, op
                    break
            else:
                yield local(base)
        elif i == 4:
            if rng.random() < .5:
                yield genome.random_base(rng, base, search.proposal_cfg, free_walls=True), "scatter"
            else:
                op = rng.choice(geometry.GROUPS)
                child = geometry.mutate(search, base, rng, op)
                yield (child, op) if child else local(base)
        elif i == 5:
            if rng.random() < .5:
                yield geometry.mutate(search, base, rng, "trap"), "trap"
            else:
                yield genome.mutate(rng, base, 1, 1, search.proposal_cfg), "fine"
        elif i == 1 and i in resets:
            style = rng.choice(STYLES)
            yield quarry_seed(rng, base, search.proposal_cfg, style), style
        elif i == 2 and i in resets:
            yield genome.random_base(rng, base, search.proposal_cfg), None
        elif i == 2:
            yield genome.mutate(rng, base, 12, 8, search.proposal_cfg), None
        else:
            yield local(base)


def survivors(records, children, winner, resets, rng, rank, state, focus_rank=None):
    """Count failed search turns separately. Unscheduled lines keep their clocks."""
    keep = [winner["base"]]
    stalls = list(state.get("line_stalls", [0]*len(children)))
    progress = list(state.get("line_progress", [0]*len(children)))
    for i, trials in enumerate(children):
        parent = records[i]
        pick = parent
        if trials:
            compare = focus_rank if i == 1 and focus_rank else rank
            candidate = min((records[j] for j in trials if j is not None), key=compare, default=None)
            improved = candidate is not None and compare(candidate) < compare(parent)
            restart = i in resets and candidate is not None
            stalls[i] = 0 if improved or restart else stalls[i]+1
            progress[i] = 0 if restart else .8*progress[i] + .2*improved
            neutral = i in (3, 5) and candidate is not None and compare(candidate) == compare(parent)
            if candidate is not None and (restart or improved or neutral or i == 4
                                          or (i == 2 and rng.random() < .25)):
                pick = candidate
        if i:
            keep.append(pick["base"])
    state.update(line_stalls=stalls, line_progress=progress)
    return keep


def migrate(state, records, children, kept, winner, tournament):
    """Only compare scheduled specialists on the same panel after local selection."""
    def risk(record):
        return max(row["two" if tournament else "damage"] for row in record["profile"].values())

    migrations = []
    if any(row["rejected"] for row in winner["profile"].values()):
        return migrations
    for i in (3, 5):
        if not children[i] or state["line_stalls"][i] < 5:
            continue
        survivor = next(records[j] for j in [i, *children[i]]
                        if j is not None and records[j]["base"] == kept[i])
        if risk(survivor) - risk(winner) + 1e-9 < (1/3 if tournament else 8):
            continue
        kept[i] = winner["base"]
        state["line_stalls"][i] = 0
        state["line_progress"][i] = 0
        migrations.append(LINES[i])
    return migrations
