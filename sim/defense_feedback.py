"""Spatial proposals from the previous training panel of the exact same layout."""
from collections import Counter
import base_genome as g
import drops
import layout
import pair_meta
from pair_arena import digest

OPS = ("first_wave", "second_wave", "breach", "deny_deploy", "critical_cluster")


def probability(history):
    wins, trials = history.get("guided", (0, 0))
    other, count = history.get("ordinary", (0, 0))
    return min(.35, max(.10, .25 + .5*((wins+1)/(trials+4) - (other+1)/(count+4))))


def index_set(mask):
    return {i for i in range(mask.bit_length()) if mask & (1 << i)}


def summarize(search, base, groups, rows, seeds, tournament):
    """One strong legal recipe per family, plus one from the remaining opponents."""
    if not hasattr(search.arena, "training_drops"):
        return {}
    strongest = {}
    for name, row in zip((k for k, group in groups.items() for _ in group), rows, strict=True):
        score, _, clear, pair = row
        if score[0] < 0:
            continue
        family = name if name in pair_meta.NAMES else "other"
        risk = (score[5], score[4], score[1]) if tournament else (clear, score[1])
        if family not in strongest or risk > strongest[family][0]:
            strongest[family] = risk, pair
    items = layout.board_of(base)[1]
    walls = {i for i, o in enumerate(items) if o["key"] == "Wall"}
    buildings = {i for i, o in enumerate(items) if i not in walls and
                 g.catalog()[o["key"]]["kind"] != "trap"}
    initial = search.cells(base)
    votes = {op: Counter() for op in OPS}
    seen = set()
    for _, pair in strongest.values():
        key = digest(pair)
        if key in seen:
            continue
        seen.add(key)
        marks = {op: set() for op in OPS}
        for zones, observed, rejected in search.arena.training_drops(base, pair, seeds):
            for k, history in enumerate(zones):
                if not history or -1 not in history or rejected[k]:
                    continue
                before = history[0] if k == 0 else zones[0].get(-1, history[0])
                lost = index_set(history[-1] & ~before)
                marks[OPS[k]].update(lost & buildings)
                marks["breach"].update(lost & walls)
                ticks = sorted(t for t in history if t >= 0)
                for a, b in zip(ticks, ticks[1:]):
                    if b-a > 300:
                        continue
                    down = index_set(history[b] & ~history[a]) & buildings
                    for i in down:
                        if any(i != j and max(abs(items[i][c]-items[j][c]) for c in ("x", "y")) <= 6
                               for j in down):
                            marks["critical_cluster"].add(i)
                for n in observed[k]:
                    order = pair[k]["orders"][n]
                    if order["card"] in search.limits["spells"] or drops.inside(order, initial):
                        continue
                    mask = history.get(order["at"], history[0])
                    if mask:
                        marks["deny_deploy"].add((drops.cell(order["x"]), drops.cell(order["y"])))
        for op in OPS:
            votes[op].update(marks[op])
    # Repeated observations across independent families add weight, never a hard priority.
    return {op: list(sorted(counts.elements())) for op, counts in votes.items() if counts}


def propose(search, base, hints, history, rng):
    ops = [op for op in OPS if hints.get(op)]
    if not ops:
        return None
    def weight(op):
        wins, attempts = history.get(op, (0, 0))
        return .12 + (wins+1)/(attempts+4)
    op = rng.choices(ops, weights=list(map(weight, ops)))[0]
    district, source, _ = layout.board_of(base)
    items = [dict(o) for o in source]
    grid = g.Grid(district, items)
    walls = [i for i, o in enumerate(items) if o["key"] == "Wall"]
    traps = [i for i, o in enumerate(items) if g.catalog()[o["key"]]["kind"] == "trap"]
    solid = [i for i in range(len(items)) if i not in walls and i not in traps]
    for _ in range(search.cfg["base_mutation"]["tries"]):
        mark = rng.choice(hints[op])
        if op == "deny_deploy":
            x, y = mark
        else:
            x, y = source[mark]["x"], source[mark]["y"]
        def nearby(pool):
            return [j for j in pool if max(abs(source[j]["x"]-x), abs(source[j]["y"]-y)) <= 7]
        neighbors = nearby(solid)
        mode = rng.choice(("move", "move", "trap", "wall", "group"))
        if mode == "trap" and traps:
            indices = [rng.choice(traps)]
        elif mode == "wall" and walls:
            indices = [rng.choice(nearby(walls) or walls)]
        elif mode == "group" and neighbors:
            indices = rng.sample(neighbors, min(3, len(neighbors)))
        elif op == "deny_deploy":
            if not solid:
                return None
            indices = [rng.choice(neighbors or solid)]
        else:
            indices = [mark]
        dx, dy = rng.randint(-5, 5), rng.randint(-5, 5)
        if len(indices) == 1:
            i = indices[0]
            if i in walls and mode == "wall":
                # Reinforce one side of the breach, or close a nearby gap.
                edges = [(a+u, b+v) for j in nearby(walls) if j != i
                         for a, b in [(source[j]["x"], source[j]["y"])]
                         for u, v in ((1,0), (-1,0), (0,1), (0,-1))
                         if grid.fits(i, a+u, b+v)]
                if edges:
                    x, y = rng.choice(edges)
                    dx = dy = 0
            dx += x-source[i]["x"]
            dy += y-source[i]["y"]
        positions = {j: (source[j]["x"]+dx, source[j]["y"]+dy) for j in indices}
        if (dx or dy) and g.transplant(grid, positions):
            # Moving a wall to another wall can just permute equivalent IDs.
            def signature(objects):
                return sorted((o["key"], o["level"], o["x"], o["y"], o.get("mode") or "")
                              for o in objects)
            if signature(items) == signature(source):
                return None
            child = g.finish(base, items, district, search.proposal_cfg)
            if child and len(search.cells(child)) >= search.cfg["min_deploy_cells"]:
                return child, op
            return None
    return None
