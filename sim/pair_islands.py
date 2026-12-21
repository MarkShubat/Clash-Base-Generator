"""Independent populations with optional adaptive search. Exchange waves, never compete for another island's slots."""
import army
import army_genome
import pair_meta
import pair_adaptive as adaptive
import placement_brute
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
    score, _, full, _ = row
    valid, damage, hp, negative_left = score[:4]
    if len(score) == 6:
        return valid, score[4], damage, negative_left, hp
    return valid, full, damage, negative_left, hp


def success(row):
    return row[0][5] if len(row[0]) == 6 else row[2]


def select(rows):
    unique = {}
    for row in sorted(rows, key=rank, reverse=True):
        unique.setdefault(identity(row[3]), row)
    return list(unique.values())


def refine(rng, pair):
    """Move one order or shift its timing, preserving the other wave."""
    child = pair.copy()
    k = rng.randrange(2)
    genome = list(placement_brute.zero_genome(pair[k]))
    if genome:
        genome[rng.randrange(len(genome))] = rng.choice(
            [(-4, 0, 0), (4, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)])
        child[k] = placement_brute.apply(pair[k], genome)
    return child


def combine(first, second):
    """Both panels contain the same number of trials."""
    a, b, f, pair = first
    c, d, g, _ = second
    return (tuple((x + y) / 2 for x, y in zip(a, c, strict=True)),
            [sorted(set(x) | set(y)) for x, y in zip(b, d, strict=True)],
            (f + g) / 2, pair)


def evolve(search, state, rng, target, batch, train, age):
    params = search.cfg["cycle"]
    cells = search.cells(target)

    policy = (adaptive.Policy(search, state, rng, target, train, age, cells)
              if state.get("adaptive") else None)
    names = NAMES + (("chaos",) if policy else ())
    search.origins = {}
    search.attack_sources = {}

    def fresh(i, slot):
        if names[i] in pair_meta.NAMES:
            pair = pair_meta.seed_pair(search, rng, target, cells, names[i], slot)
        else:
            pair = search.random_pair(rng, target)
        return policy.fresh(pair, names[i] == "chaos") if policy else pair

    # Append to a copy so a resumed four-island run retains every parent and clock.
    islands = list(state.get("islands") or [dict(pairs=state["hall"])])
    if state.get("human_guest"):
        # Audition the immigrant on this target before it can enter the hall.
        islands[0] = dict(islands[0], pairs=[*islands[0]["pairs"], state["human_guest"]])
    for i in range(len(islands), len(names)):
        islands.append(dict(pairs=[fresh(i, slot) for slot in range(SIZE)]))
    if len(islands) != len(names):
        raise ValueError("Неизвестный набор островов")
    if policy:
        # One batch keeps eight workers busy even with four parents per island.
        all_parents = iter(batch(target, [p for island in islands for p in island["pairs"]], train))
        parents = [[next(all_parents) for _ in island["pairs"]] for island in islands]
        policy.prepare(islands, parents)
        if not policy.openings:
            policy.openings = adaptive.opening_archive([r for group in parents for r in group])
    else:
        parents = [batch(target, island["pairs"], train) for island in islands]
    for island in islands:
        for key, sources in island.get("sources", {}).items():
            search.attack_sources[bytes.fromhex(key)] = list(sources)
    old = {identity(row[3]) for group in parents for row in group}
    updated, restarts = [], []
    offspring = set()
    accepted = generated = local = 0
    extra = range(train.stop, train.stop + len(train))
    finalists = []
    pools = []
    proposals = []
    for i, (island, rows) in enumerate(zip(islands, parents, strict=True)):
        stall = island.get("stall", 0)
        scale = (2 if stall >= 25 else 1) * (2 if i == 2 else 1)
        children = []
        labels = []
        if policy and age > params["warmup"]:
            children, labels = policy.children(i, island, select(rows)[:SIZE], fresh, fill_wave, refine)
            local += sum(op in ("local", "champion") for op, _ in labels)
        elif age > params["warmup"]:
            leaders = select(rows)[:SIZE]
            for j, (_, bad, _, pair) in enumerate(leaders):
                child = pair.copy()
                wave = rng.randrange(2)
                if j == 1 and rank(leaders[0])[2] >= 95:
                    children.append(refine(rng, leaders[0][3]))
                    local += 1
                    continue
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
        archive = island.get("archive", [])
        if policy and island.get("steady"):
            archive = archive + [island["steady"]]
        proposals.append((children, labels, children + archive))

    # Small, uneven adaptive quotas would leave workers idle with one batch per island.
    evaluated_all = iter(batch(target, [p for _, _, group in proposals for p in group], train))
    for island, rows, (children, labels, group) in zip(islands, parents, proposals, strict=True):
        evaluated = [next(evaluated_all) for _ in group]
        offspring.update(identity(r[3]) for r in evaluated[:len(children)])
        group = select(rows + evaluated)
        # Give a consistent near-clear a chance even if two lucky clears beat it.
        steady = max(group, key=lambda r: (r[0][0], r[0][1]))
        shortlist = select(group[:2] + [steady])
        if policy and island.get("steady"):
            key = identity(island["steady"])
            shortlist = select(shortlist + [r for r in group if identity(r[3]) == key])
        learning = {}
        if policy:
            learning = adaptive.learn(island, labels, evaluated[:len(children)], rows, rank)
            for (op, parent), child, donor in zip(labels, evaluated, policy.donors[i]):
                key = identity(child[3])
                if key not in old:
                    source = f"{names[i]}:{op}" + (f":{names[donor]}" if donor is not None else "")
                    sources = search.attack_sources.setdefault(key, [])
                    if source not in sources:
                        sources.append(source)
                policy.observe(op, parent[3], child[3])
                policy.wins[op] += int(rank(child) > rank(parent))
        pools.append((group, shortlist, learning))
        finalists.extend(shortlist)

    # Batch across islands to keep workers busy. Holdout never participates here.
    reviews = batch(target, [r[3] for r in finalists], extra)
    reviewed = {identity(r[3]): combine(r, v)
                for r, v in zip(finalists, reviews, strict=True)}
    review_by_id = {identity(r[3]): r for r in reviews}
    train_counts, review_counts = [], []
    for i, (island, (group, shortlist, learning)) in enumerate(zip(islands, pools, strict=True)):
        top = select([reviewed[identity(r[3])] for r in shortlist])
        for r in top:
            search.origins.setdefault(identity(r[3]), names[i])
        if policy:
            def counts(rows):
                return f"{names[i]}:{round(sum(r[2] for r in rows)*len(train))}/{len(rows)*len(train)}"
            train_counts.append(counts(group))
            review_counts.append(counts([review_by_id[identity(r[3])] for r in shortlist]))
            # For equal total clears prefer candidates that succeed on both
            # halves. Keep eligibility for verification unchanged.
            training = {identity(r[3]): r for r in shortlist}
            def stable(row):
                key = identity(row[3])
                return (*rank(row)[:2], min(success(training[key]), success(review_by_id[key])), *rank(row)[2:])
            top.sort(key=stable, reverse=True)
            # Preserve an attack that cleared both halves even when a lucky
            # training-only pair outranks it on damage next generation.
            steady = [r for r in top if r[0][0] == 0 and stable(r)[2] > 0]
            if steady:
                learning["steady"] = steady[0][3]
            elif island.get("steady") and island.get("panel") == train.start:
                learning["steady"] = island["steady"]
        keys = {identity(r[3]) for r in top}
        group = top + [r for r in group if identity(r[3]) not in keys]
        best = rank(top[0])[:3]
        # Never compare scores from different panels; retain the restart clock.
        stall = island.get("stall", 0)
        if island.get("panel") == train.start:
            stall = stall + 1 if best <= tuple(island["best"]) else 0
        chosen = [row[3] for row in group[:SIZE]]
        if names[i] == "chaos":
            chosen = adaptive.unusual(group, [p for a in updated for p in a["pairs"]])
            stall = 0
        elif stall >= PATIENCE[i]:
            restarts.append(i)
            chosen = chosen[:1]
            stall = 0
        accepted += sum(identity(p) in offspring - old for p in chosen)
        offset = age % SIZE if restarts and restarts[-1] == i else 0
        chosen.extend(fresh(i, (offset + slot) % SIZE) for slot in range(SIZE - len(chosen)))
        archive = [r[3] for r in top if r[0][0] == 0 and success(r) > 0][:2]
        if policy:
            retained = [*chosen, *(archive or island.get("archive", []))]
            if learning.get("steady"):
                retained.append(learning["steady"])
            learning["sources"] = {key.hex(): search.attack_sources[key] for p in retained
                                   if (key := identity(p)) in search.attack_sources}
        updated.append(dict(name=names[i], pairs=chosen, best=list(best), stall=stall, **learning,
                            panel=train.start, archive=archive or island.get("archive", [])))
    population = [p for island in updated for p in island["pairs"]]
    def army(pair, waves):
        return tuple(tuple(sorted(o["card"] for o in pair[k]["orders"]
                                  if o["card"] not in search.limits["spells"])) for k in waves)
    stats = f"local={local} accepted_children={accepted}/{generated}"
    for label, waves in (("armies", [0, 1]), ("wave1", [0]), ("wave2", [1])):
        stats += f" unique_{label}={len({army(p, waves) for p in population})}/{len(population)}"
    stats += " island_damage=" + ",".join(f"{i['name']}={i['best'][2]}" for i in updated)
    if policy:
        search.openings = adaptive.opening_archive([r for group, _, _ in pools for r in group])
        stats += " " + policy.metrics(population)
        stats += " island_behavior=" + ",".join(
            f"{island['name']}:{adaptive.diversity(island['pairs'])}" for island in updated)
        new_ids = offspring - old
        stats += " island_accepted=" + ",".join(
            f"{island['name']}:{sum(identity(p) in new_ids for p in island['pairs'])}"
            for island in updated)
        stats += " island_train_clears=" + ",".join(train_counts)
        stats += " island_review_clears=" + ",".join(review_counts)
        stats += " budget=" + (",".join(map(str, policy.counts)) if generated else "-")
        stats += f" opening_archive={len(search.openings)}"
    return (select(reviewed.values()), updated, restarts, stats,
            len(offspring - old))
