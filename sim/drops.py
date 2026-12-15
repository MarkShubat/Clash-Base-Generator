"""Высадки без отказов по построению: сдвиг точек в зону высадки до боя (без лишних боёв).

Зона на тике 0 входит в зону любого более позднего тика (здания только разрушаются), поэтому высадка
внутри неё не может быть отклонена из-за зоны. Высадки за её пределами нужны, когда игра рассчитывает на
расширение зоны по ходу боя: такие помечаются "late": true, их не трогаем, а движок может их отклонить,
и это штрафуется при отборе. Зона - модель sim/zone.py (reachable), в тестах - любое множество клеток.
"""
import math


def cell(value):
    return math.floor(value + 0.5)


def inside(order, zone):
    return (cell(order["x"]), cell(order["y"])) in zone


def moved(order, zone):
    """Тот же ордер в ближайшей клетке зоны (центр клетки); пометка late снимается."""
    x, y = order["x"], order["y"]
    nearest = min(zone, key=lambda c: ((c[0] - x) ** 2 + (c[1] - y) ** 2, c))
    return {**{k: v for k, v in order.items() if k != "late"}, "x": nearest[0], "y": nearest[1]}


def units(recipe, spells):
    return [i for i, order in enumerate(recipe["orders"]) if order["card"] not in spells]


def snap(recipe, zone, spells):
    """Все войска вне зоны, кроме помеченных late, переносятся в ближайшую клетку зоны."""
    if not zone:
        return recipe
    orders = [moved(o, zone) if i in set(units(recipe, spells)) and not o.get("late") and not inside(o, zone) else o
              for i, o in enumerate(recipe["orders"])]
    return {**recipe, "orders": orders}


def mark_late(recipe, zone, spells):
    """Помечает существующие высадки вне зоны (например, у эталона), чтобы snap их не ломал."""
    orders = [{**o, "late": True} if i in set(units(recipe, spells)) and not inside(o, zone) else o
              for i, o in enumerate(recipe["orders"])]
    return {**recipe, "orders": orders}


def repair_rejected(recipe, rejected, zone, spells):
    """Чинит высадки, отклонённые движком: перенос в ближайшую клетку зоны, время не меняется."""
    if not zone:
        return recipe
    fix = set(rejected) & set(units(recipe, spells))
    return {**recipe, "orders": [moved(o, zone) if i in fix else o for i, o in enumerate(recipe["orders"])]}
