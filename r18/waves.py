"""R18 constraints apply to one completed army. No extra policy inputs."""
HASTE = 'Endless Haste'
PEKKA = 'Super PEKKA'
TASKS = {'haste': (HASTE, 1), 'freeze': ('Frost', 1),
         'sparky': ('Mega Sparky', 1), 'golem': ('Mountain Golem', 1),
         'inferno': ('InfernoDragon', 1), 'carts': ('Siege Cart Squad', 2)}
STYLES = set(TASKS) | {'air', 'nopekka'}


def matches(style, cards, costs, air, capacity):
    if style == 'air':
        return 5 * sum(costs[c] for c in cards if c in air) >= 3 * capacity
    if style == 'nopekka':
        return PEKKA not in cards
    if style in TASKS:
        card, n = TASKS[style]
        return cards.count(card) >= n
    return False


def constraint(style, phase, first_met, seed):
    if style not in STYLES:
        return None
    if style == 'haste':
        return None if phase else style
    # Adjacent training seeds form a pair on the same board.
    # One explores wave one. Its peer can satisfy the task naturally
    # in wave one, otherwise wave two completes it in full.
    if phase == 0:
        return style if seed % 2 == 0 else None
    return None if first_met else style


def restrict(legal, task, names, counts, spells, kind, air_mask, cost, left, capacity):
    # Reserve only the missing space. Support can be picked before the core.
    if task == 'air' and not kind:
        missing = (3 * capacity + 4) // 5 - int(cost[air_mask] @ counts[air_mask])
        # With the current roster every multiple of five >=10 is fillable
        # by 10/15-space air cards. Avoid stranding five unfillable spaces.
        if missing > 0:
            legal &= air_mask | (cost <= left - max(10, missing))
            if missing > 5:
                legal &= ~air_mask | (cost != left - 5) | (cost >= missing)
    elif task == 'nopekka':
        legal[names.index(PEKKA)] = False
    elif task in TASKS:
        card, n = TASKS[task]
        i = names.index(card)
        if kind == int(card in spells) and counts[i] < n:
            if not legal[i]:
                raise ValueError(('impossible task', task))
            legal &= cost <= left - cost[i] * (n - counts[i])
            legal[i] = True
