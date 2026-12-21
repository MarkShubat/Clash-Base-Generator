"""Spell operators for adaptive pairs. Inputs are immutable checkpoint recipes."""
import math

import base_genome
import layout

DEFENSE = {"Cannon", "Spear Thrower", "Air Defense", "Multi Cannon", "Bomb Tower",
           "Multi Mortar", "Super Wizard Tower", "Air Bombs", "Rapid Rockets",
           "Crusher", "Mega Tesla", "Giant Cannon", "Rocket Artillery", "Inferno Tower",
           "Blast Bow", "Reflector", "Goblin Thrower", "Mini-Minion Hive"}
OPS = ("move", "retarget", "replace", "rebuild", "group", "timing", "crossover", "joint")


def targets(base):
    catalog = base_genome.catalog()
    groups = dict(walls=[], buildings=[], defenses=[], centers={})
    for index, item in enumerate(layout.board_of(base)[1]):
        k = item["key"]
        if catalog[k]["kind"] == "trap":
            continue
        x, y = (item[a] + (catalog[k][d]-1)/2 for a, d in (("x", "width"), ("y", "height")))
        groups["walls" if k == "Wall" else "buildings"].append((x, y))
        if k != "Wall":
            groups["centers"][index] = (x, y)
        if k in DEFENSE:
            groups["defenses"].append((x, y))
    return groups


def clamp(x):
    return round(max(0, min(49, x)), 3)


def aim(rng, card, units, groups, chaos):
    buildings = groups["buildings"]
    defenses = groups["defenses"] or buildings
    if chaos or rng.random() < .12:
        return rng.randrange(50), rng.randrange(50)
    if card == "Jump" and groups["walls"]:
        return rng.choice(groups["walls"])
    if card == "Frost":
        a = rng.choice(defenses)
        near = [b for b in defenses if math.dist(a, b) <= 6]
        return tuple(round(sum(p[i] for p in near)/len(near), 2) for i in (0, 1))
    if card in ("Endless Haste", "Heal", "Rage") and units:
        u = rng.choice(units)
        goal = rng.choice(defenses)
        fraction = rng.uniform(.1, .45) if card == "Endless Haste" else rng.uniform(.35, .85)
        return tuple(clamp(u[k] + fraction*(v-u[k])) for k, v in zip(("x", "y"), goal))
    return rng.choice(defenses if card in ("Lightning", "Graveyard") else buildings)


def schedule(rng, spells, units, chaos=False):
    # A single draw for the whole graveyard group. Stable sorting puts opening
    # spells before any troops at the same tick.
    start = min(10, min((o["at"] for o in units), default=0))
    graves = [o for o in spells if o["card"] == "Graveyard"]
    reserve = rng.choice(graves) if graves and rng.random() < .10 else None
    for o in spells:
        if chaos:
            o["at"] = rng.randint(0, 3000)
        elif o["card"] == "Graveyard":
            o["at"] = rng.randint(1800, 3200) if o is reserve else 0
        elif o["card"] == "Lightning":
            # Delayed reset is a scheduled command, not an event callback.
            o["at"] = 0 if rng.random() < .8 else rng.randint(40, 2200)
        else:
            o["at"] = rng.randint(0, start) if rng.random() < .99 else rng.randint(11, 1800)


def edit(rng, recipe, limits, groups, op, donor=None, chaos=False):
    costs = limits["spells"]
    units = [o for o in recipe["orders"] if o["card"] not in costs]
    source = donor if op == "crossover" and donor else recipe
    spells = [dict(o) for o in source["orders"] if o["card"] in costs]
    if op == "rebuild":
        spells.clear()
    if op == "replace" and spells:
        old = spells.pop(rng.randrange(len(spells)))
        free = limits["spell_spaces"] - sum(costs[o["card"]] for o in spells)
        options = [c for c in costs if c != old["card"] and costs[c] <= free]
        if options:
            spells.append(dict(card=rng.choice(options)))
        else:
            spells.append(old)
    left = limits["spell_spaces"] - sum(costs[o["card"]] for o in spells)
    while left > 0:
        card = rng.choice([c for c in costs if costs[c] <= left])
        spells.append(dict(card=card))
        left -= costs[card]
    chosen = rng.choice(spells)
    shift = (rng.choice([-2, -1, 1, 2]), rng.randint(-2, 2))
    for o in spells:
        if "x" not in o or op == "init" or (op in ("retarget", "joint") and o is chosen):
            o["x"], o["y"] = aim(rng, o["card"], units, groups, chaos)
        elif op == "group" or (op == "move" and o is chosen):
            o["x"], o["y"] = clamp(o["x"]+shift[0]), clamp(o["y"]+shift[1])
    if op in ("init", "timing", "replace", "rebuild") or any("at" not in o for o in spells):
        schedule(rng, spells, units, chaos)
    # Early lightning bolts can concentrate on one priority target.
    bolts = [o for o in spells if o["card"] == "Lightning" and o["at"] == 0]
    if len(bolts) > 1 and op in ("init", "rebuild", "timing") and not chaos:
        for o in bolts[1:]:
            o.update(x=bolts[0]["x"], y=bolts[0]["y"])
    return {**recipe, "orders": sorted(spells + units, key=lambda o: o["at"])}


def finish_target(recipe, groups, outcomes):
    """Aim at the weakest building still standing in every training outcome."""
    candidates = [(max(hp), index) for index, hp in enumerate(zip(*outcomes, strict=True))
                  if index in groups["centers"] and min(hp) > 0]
    if not candidates:
        return recipe
    x, y = groups["centers"][min(candidates)[1]]
    return dict(recipe, orders=[dict(o, x=x, y=y) if o["card"] == "Lightning" and o["at"] == 0
                                else o for o in recipe["orders"]])
