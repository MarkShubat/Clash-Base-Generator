"""Golem Quarry opening pairs. Only initialization and replenishment use these priors."""
import army
import army_genome
import layout

NAMES = ("golem", "sparky", "ground", "hybrid", "dragons")
HASTE, FROST, GRAVE = "Endless Haste", "Frost", "Graveyard"
GIANT, HOG, BARB, RAM = "Super Giant", "Hog Squad", "Super Barbarian", "Battle Ram"
MINER, PEKKA = "Super Miner", "Super PEKKA"
BALLOON, MINIONS = "Rocket Balloon Squad", "Minion Squad"
AIR = [BALLOON, "Skeleton Barrel Squad", "InfernoDragon"]
SUPPORT = [GIANT, HOG, BARB, RAM]


def roster(rng, kind, wave, slot, limits):
    """Four slots cover spell alternatives. Wave indices are zero-based."""
    cost = {k: v["spaces"] for k, v in limits["units"].items()}
    budget = limits["troop_spaces"]
    alternate = (slot >> wave) & 1
    if kind == "hybrid":
        if wave == 0:
            return [BALLOON] * 16 + [MINIONS], [HASTE, GRAVE, GRAVE]
        kind = ("golem", "sparky")[slot % 2]
    if kind == "dragons":
        if wave == 0 or slot >= 2:
            # 2x40 + 10x15 + 2x10 or 3x40 + 8x15 + 10.
            dragons = 2 + slot % 2
            cards = ["Super Dragon"] * dragons + AIR + rng.choices(AIR, k=11 - 2 * dragons)
            cards += [MINIONS] * (4 - dragons)
            return cards, [FROST if wave else HASTE, GRAVE, GRAVE]
        kind = ("golem", "sparky")[slot]
        alternate = rng.randrange(2)
    if kind == "golem":
        cards = ["Mountain Golem"]
        if slot < 2:
            cards += [GIANT, PEKKA, PEKKA]
        pool = SUPPORT + [MINER, PEKKA, "Siege Cart Squad"]
        if wave == 0:
            spells = [HASTE] + ([GRAVE, GRAVE] if alternate else [FROST])
        else:
            spells = [FROST, GRAVE if alternate else FROST]
    elif kind == "sparky":
        cards, pool = ["Mega Sparky"], SUPPORT
        if wave == 0:
            spells = [HASTE] if rng.random() < 0.9 else []
            costs = limits["spells"]
            left = limits["spell_spaces"] - sum(costs[s] for s in spells)
            while choices := [s for s in costs if s != HASTE and costs[s] <= left]:
                spells.append(rng.choice(choices))
                left -= costs[spells[-1]]
        else:
            spells = [FROST, GRAVE, GRAVE] if alternate else [FROST, FROST]
    elif kind == "ground":
        cards = [HOG, MINER] * rng.randint(2, 4)
        if rng.choice([True, False]):
            cards.append(PEKKA)
        pool = [HOG, MINER, BARB, RAM, GIANT, "Siege Cart Squad"]
        spells = [GRAVE, GRAVE, FROST if alternate else GRAVE]
    else:
        raise ValueError(kind)
    left = budget - sum(cost[c] for c in cards)
    while choices := [c for c in pool if cost[c] <= left]:
        cards.append(rng.choice(choices))
        left -= cost[cards[-1]]
    return cards, spells


def seed_pair(search, rng, target, cells, kind, slot):
    district, items, _ = layout.board_of(target)
    pair = []
    for wave in range(2):
        cards, spells = roster(rng, kind, wave, slot, search.limits)
        recipe = army_genome.deploy(rng, district, items, f"wave{wave+1}",
                                    search.cfg["random_attack"], cells, cards, spells, search.limits)
        errors = army.problems(recipe, search.limits)
        if army.spaces(recipe, search.limits)[0] != search.limits["troop_spaces"]:
            errors.append("Incomplete meta army")
        if errors:
            raise ValueError((kind, errors))
        pair.append(recipe)
    return pair
