"""Геном атаки для коэволюции: случайная армия в лимитах и мутации состава (config/capital_army.json)."""

import army
import base_genome
import coevo
import drops
from run_attack import LAST


def random_recipe(rng, district, items, name, config, settings, zone):
    """Случайная армия в лимитах, высадки из нескольких точек зоны (клетки (x, y)); заклинания у зданий базы."""
    cost = {n: u["spaces"] for n, u in config["units"].items()}
    cards, left = [], config["troop_spaces"]
    while fit := [n for n in cost if cost[n] <= left]:
        cards.append(rng.choice(fit))
        left -= cost[cards[-1]]
    spells, left = [], config["spell_spaces"]
    while fit := [n for n, c in config["spells"].items() if c <= left]:
        spells.append(rng.choice(fit))
        left -= config["spells"][spells[-1]]
    return deploy(rng, district, items, name, settings, zone, cards, spells, config)


def troop_plan(rng, cards, zone, limits, style=None):
    """Sample an opening and reinforcements. No roster or timing bonus in fitness."""
    if not cards:
        return []
    style = style or rng.choice(("lead", "waves", "free"))
    cells = sorted(zone)
    count = rng.randint(1, min(len(cards), len(cells)))
    points = rng.sample(cells, count)
    positions = points + rng.choices(points, k=len(cards)-count)
    rng.shuffle(positions)
    cards = list(cards)
    rng.shuffle(cards)
    horizon = rng.randint(1, LAST)
    if style == "lead":
        # Housing cost is a proxy for the main unit. Ties are randomized.
        main = max(cards, key=lambda c: limits["units"][c]["spaces"])
        cards.remove(main)
        cards.insert(0, main)
        first = rng.randint(0, min(40, horizon-1))
        times = [first] + sorted(rng.randint(first+1, horizon) for _ in cards[1:])
    elif style == "waves":
        times = sorted(rng.randint(0, horizon) for _ in range(rng.randint(1, len(cards))))
        times[0] = 0
        times += rng.choices(times, k=len(cards)-len(times))
    else:
        times = [rng.randint(0, LAST) for _ in cards]
        times[0] = rng.randint(0, min(times))
    return [dict(card=c, x=x, y=y, at=t)
            for c, (x, y), t in zip(cards, positions, times, strict=True)]


def redeploy(rng, recipe, limits, zone):
    """Change only troops, preserving spell orders and the entire roster."""
    orders = [dict(o) for o in recipe["orders"]]
    troops = [o for o in orders if o["card"] in limits["units"]]
    if not troops or not zone:
        return recipe
    if rng.random() < .5:
        orders = [o for o in orders if o["card"] in limits["spells"]]
        orders += troop_plan(rng, [o["card"] for o in troops], zone, limits)
    else:
        points = sorted(zone)
        for order in rng.sample(troops, rng.randint(1, len(troops))):
            order["at"] = rng.randint(0, LAST)
            if rng.random() < .5:
                order["x"], order["y"] = rng.choice(points)
                order.pop("late", None)
    return dict(recipe, orders=sorted(orders, key=lambda o: o["at"]))


def deploy(rng, district, items, name, settings, zone, cards, spells, limits):
    orders = troop_plan(rng, cards, zone, limits)
    catalog = base_genome.catalog()
    targets = [item for item in items if item["key"] != "Wall" and catalog[item["key"]]["kind"] != "trap"]
    for card in spells:
        target = rng.choice(targets)
        width, height = catalog[target["key"]]["width"], catalog[target["key"]]["height"]
        orders.append({"card": card, "x": target["x"] + (width - 1) / 2, "y": target["y"] + (height - 1) / 2,
                       "at": rng.randint(settings["spell_first"], settings["spell_last"])})
    return {"name": name, "district": district, "orders": sorted(orders, key=lambda o: o["at"])}


def mutate_army(rng, recipe, config, settings):
    """Меняет состав: замена карты, добавление, удаление; всегда в пределах мест. None - мутация не вышла."""
    unit_cost = {n: u["spaces"] for n, u in config["units"].items()}
    orders = [dict(o) for o in recipe["orders"]]
    units = [i for i, o in enumerate(orders) if o["card"] in unit_cost]
    spells = [i for i, o in enumerate(orders) if o["card"] in config["spells"]]
    troops, spell_used = army.spaces(recipe, config)
    weights = settings["weights"]
    op = rng.choices(list(weights), list(weights.values()))[0]
    extra = []
    if op == "replace" and units:
        i = rng.choice(units)
        options = [n for n, c in unit_cost.items() if n != orders[i]["card"]
                   and c <= config["troop_spaces"] - troops + unit_cost[orders[i]["card"]]]
        if options:
            orders[i]["card"] = rng.choice(options)
            troops += unit_cost[orders[i]["card"]] - unit_cost[recipe["orders"][i]["card"]]
    elif op == "remove" and len(units) > 1:
        i = rng.choice(units)
        troops -= unit_cost[orders[i]["card"]]
        del orders[i]
    elif op == "respell" and spells:
        i = rng.choice(spells)
        options = [n for n, c in config["spells"].items() if n != orders[i]["card"]
                   and c <= config["spell_spaces"] - spell_used + config["spells"][orders[i]["card"]]]
        if options:
            orders[i]["card"] = rng.choice(options)
    # оставшееся место добираем, пока выпадает refill; новые карты встают у уже высаженных
    anchors = [o for o in orders if o["card"] in unit_cost]
    while anchors and (fit := [n for n, c in unit_cost.items() if c <= config["troop_spaces"] - troops]) \
            and (op == "add" or rng.random() < settings["refill"]):
        anchor, card = rng.choice(anchors), rng.choice(fit)
        extra.append({"card": card, "x": anchor["x"], "y": anchor["y"], "at": min(LAST, anchor["at"] + rng.randint(0, 100))})
        troops += unit_cost[card]
        op = "refill"
    orders = sorted(orders + extra, key=lambda o: o["at"])
    child = {**recipe, "orders": orders}
    return child if not army.problems(child, config) and child["orders"] != recipe["orders"] else None


def mutate(rng, recipe, config, settings, time_jitter, placement_jitter, share, zone=None, rejected=()):
    """Состав (settings['share']) или тайминги и точки; затем высадки сдвигаются в зону (sim/drops.py).

    rejected - номера высадок рецепта, отклонённых движком: с вероятностью settings['repair'] ребёнок - это
    сам рецепт с этими высадками, перенесёнными в зону.
    """
    spells = config["spells"]
    if rejected and zone and rng.random() < settings["repair"]:
        fixed = drops.repair_rejected(recipe, rejected, zone, spells)
        if fixed["orders"] != recipe["orders"]:
            return fixed
    child = mutate_army(rng, recipe, config, settings) if rng.random() < settings["share"] else None
    child = child or coevo.mutate_attack(rng, recipe, time_jitter, placement_jitter, share)
    return drops.snap(child, zone, spells) if zone else child
