"""Nine independent populations. Exchange waves, never compete for another island's slots."""
import army
import army_genome
import pair_meta
from pair_arena import digest

SIZE = 4
NAMES = ("elite", "random", "wide", "cross") + pair_meta.NAMES
PATIENCE = (50, 75, 100, 125, 80, 90, 110, 120, 105)


def fill_wave(rng, recipe, limits):
    """Fill new offspring without rewriting checkpoint parents or champions."""
    left = limits["troop_spaces"] - army.spaces(recipe, limits)[0]
    if left <= 0:
        return recipe
    orders = recipe["orders"].copy()
    units = limits["units"]
    anchors = [o for o in orders if o["card"] in units]
    while left:
        fit = [card for card, unit in units.items() if unit["spaces"] <= left]
        if not fit or not anchors:
            break
        card = pair_meta.MINIONS if left == 10 and pair_meta.MINIONS in fit else rng.choice(fit)
        orders.append({**rng.choice(anchors), "card": card})
        left -= units[card]["spaces"]
    return {**recipe, "orders": sorted(orders, key=lambda o: o["at"])}


def identity(pair):
    return digest([r["orders"] for r in pair])


def rank(row):
    (valid, damage, hp, negative_left), _, full, _ = row
    return valid, full, damage, negative_left, hp


def select(rows):
    unique = {}
    for row in sorted(rows, key=rank, reverse=True):
        unique.setdefault(identity(row[3]), row)
    return list(unique.values())


def evolve(search, state, rng, target, batch, train, age):
    params = search.cfg["cycle"]
    cells = search.cells(target)

    def fresh(i, slot):
        if NAMES[i] in pair_meta.NAMES:
            return pair_meta.seed_pair(search, rng, target, cells, NAMES[i], slot)
        return search.random_pair(rng, target)

    # Append to a copy so a resumed four-island run retains every parent and clock.
    islands = list(state.get("islands") or [dict(pairs=state["hall"])])
    for i in range(len(islands), len(NAMES)):
        islands.append(dict(pairs=[fresh(i, slot) for slot in range(SIZE)]))
    parents = [batch(target, island["pairs"], train) for island in islands]
    old = {identity(row[3]) for group in parents for row in group}
    all_rows, updated, restarts = [], [], []
    accepted = generated = 0
    for i, (island, rows) in enumerate(zip(islands, parents, strict=True)):
        stall = island.get("stall", 0)
        scale = (2 if stall >= 25 else 1) * (2 if i == 2 else 1)
        children = []
        if age > params["warmup"]:
            for j, (_, bad, _, pair) in enumerate(select(rows)[:SIZE]):
                child = pair.copy()
                wave = rng.randrange(2)
                if j == 0 and (age % 20 == 0 or (i == 3 and age % 3 == 0)):
                    donor = rng.choice([group for group in parents if group is not rows])
                    child[wave] = rng.choice(donor)[3][wave]
                else:
                    for k in (range(2) if rng.random() < (0.5 if i == 3 else 0.15) else [wave]):
                        child[k] = army_genome.mutate(
                            rng, pair[k], search.limits, search.cfg["army_mutation"],
                            params["time"] * scale, params["distance"] * scale,
                            min(1, params["share"] * scale), cells, bad[k])
                children.append([fill_wave(rng, r, search.limits) for r in child])
        generated += len(children)
        group = select(rows + batch(target, children, train))
        all_rows.extend(group)
        best = rank(group[0])[:3]
        stall = stall + 1 if best <= tuple(island.get("best", ())) else 0
        chosen = [row[3] for row in group[:SIZE]]
        if stall >= PATIENCE[i]:
            restarts.append(i)
            chosen = chosen[:1]
            stall = 0
        accepted += sum(identity(p) not in old for p in chosen)
        offset = age % SIZE if restarts and restarts[-1] == i else 0
        chosen.extend(fresh(i, (offset + slot) % SIZE) for slot in range(SIZE - len(chosen)))
        updated.append(dict(name=NAMES[i], pairs=chosen, best=list(best), stall=stall))
    population = [p for island in updated for p in island["pairs"]]
    def army(pair, waves):
        return tuple(tuple(sorted(o["card"] for o in pair[k]["orders"]
                                  if o["card"] not in search.limits["spells"])) for k in waves)
    stats = f"accepted_children={accepted}/{generated}"
    for label, waves in (("armies", [0, 1]), ("wave1", [0]), ("wave2", [1])):
        stats += f" unique_{label}={len({army(p, waves) for p in population})}/{len(population)}"
    stats += " island_damage=" + ",".join(f"{i['name']}={i['best'][2]}" for i in updated)
    return (select(all_rows), updated, restarts, stats,
            len({identity(r[3]) for r in all_rows} - old))
