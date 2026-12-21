"""Optional adaptive policy. Nothing here receives verification outcomes."""
from collections import Counter, defaultdict
from statistics import mean

import army_genome
import drops
import pair_spells as spells
from pair_arena import digest


def allocate(rng, islands):
    """36 offspring including three chaos trials; cap shares to keep all islands active."""
    counts = [2] * 9 + [3]
    for _ in range(15):
        weights = []
        for i, island in enumerate(islands[:9]):
            valid, full, damage = island.get("best", (0, 0, 0))
            progress = island.get("progress", 0)
            recovery = int(island.get("stall", 0) >= 20 and damage < 90)
            priority = (2*full + int(damage >= 95)) if valid == 0 else 0
            weights.append((1 + 3*progress + priority + recovery) if counts[i] < 6 else 0)
        counts[rng.choices(range(9), weights)[0]] += 1
    return counts


def pick(rng, history, options):
    # Smoothed success rates, bounded memory, nonzero exploration floor.
    weights = []
    for op in options:
        wins, tries = history.get(op, (0, 0))
        weights.append(.12 + (wins+1)/(tries+4))
    return rng.choices(options, weights)[0]


def learn(island, labels, rows, parents, rank):
    history = {k: [w*.95, n*.95] for k, (w, n) in island.get("operators", {}).items()}
    improved = 0
    for (label, parent), row in zip(labels, rows, strict=True):
        w, n = history.get(label, (0, 0))
        history[label] = [w + int(rank(row) > rank(parent)), n+1]
        improved += rank(row) > max(map(rank, parents))
    return dict(operators=history, progress=.8*island.get("progress", 0) + .2*bool(improved))


def behavior(pair):
    return Counter((k, o["card"], o["x"]//6, o["y"]//6, o["at"]//300)
                   for k, r in enumerate(pair) for o in r["orders"])


def diversity(pairs):
    signatures = [behavior(pair) for pair in pairs]
    unique = len({frozenset(sig.items()) for sig in signatures})
    distances = [1 - (a & b).total() / max(1, (a | b).total())
                 for i, a in enumerate(signatures) for b in signatures[:i]]
    return f"{unique}/{len(pairs)}:{mean(distances) if distances else 0:.3f}"


def unusual(group, population):
    best = group[0]
    signatures = [behavior(p) for p in population]
    def novelty(row):
        a = behavior(row[3])
        return min(1 - (a & b).total() / (a | b).total() for b in signatures)
    contenders = [r for r in group[1:] if r[0][0] == 0 and r[0][1] >= best[0][1]-20]
    picked = [best]
    if contenders:
        picked.append(max(contenders, key=novelty))
    return [r[3] for r in (picked+[r for r in group if r not in picked])[:3]]


def training_zone(search, target, first, train, cells):
    # A fixed coordinate common to the training outcomes. Never dynamically
    # snap the recipe to the result of a review/verification battle.
    if not getattr(search, "after_cells", None):
        return []
    expanded = None
    for seed in train:
        result = search.arena.first_attack(target, first, seed)
        if result["rejected"] or result["percent"] == 100:
            return []
        dead = frozenset(i for i, hp in enumerate(result["remaining"]) if hp <= 0)
        available = search.after_cells(target, dead) - cells
        expanded = available if expanded is None else expanded & available
    return sorted(expanded or ())


def advance(rng, recipe, costs, available):
    orders = recipe["orders"].copy()
    i = rng.choice(drops.units(recipe, costs))
    x, y = rng.choice(available)
    orders[i] = dict(orders[i], x=x, y=y, late=True)
    return dict(recipe, orders=orders)


def opened_at(histories, reachable, at):
    if not histories or any(not h or at not in h or h[at] == h[0] for h in histories):
        return set()
    return set.intersection(*(reachable(h[at]) - reachable(h[0]) for h in histories))


def reinforce(rng, recipe, costs, histories, reachable):
    """Keep the prefix intact. Move one card or a group at the same or a later tick."""
    if not histories or not all(histories):
        return None
    orders = recipe["orders"].copy()
    units = drops.units(recipe, costs)
    times = sorted({orders[i]["at"] for i in units if orders[i]["at"] > 0})
    rng.shuffle(times)
    for at in times:
        cells = opened_at(histories, reachable, at)
        if not cells:
            continue
        first = rng.choice([i for i in units if orders[i]["at"] == at])
        others = [i for i in units if i != first and orders[i]["at"] >= at]
        group = [first]
        if others and rng.random() < .5:
            group += rng.sample(others, rng.randint(1, len(others)))
        x, y = rng.choice(sorted(cells))
        for i in group:
            orders[i] = dict(orders[i], x=x, y=y, late=True)
        return dict(recipe, orders=orders)
    return None


def opening_archive(rows):
    """Compare first waves by results with distinct follow-ups on one train panel."""
    groups = defaultdict(dict)
    for score, _, full, pair in rows:
        if score[0] == 0:
            full = score[4] if len(score) == 6 else full
            groups[digest(pair[0]["orders"])][digest(pair[1]["orders"])] = (full, score[1], pair[0])
    ranked = []
    for group in groups.values():
        if len(group) >= 2:
            ranked.append((mean(v[0] for v in group.values()), mean(v[1] for v in group.values()),
                           next(iter(group.values()))[2]))
    return [r[2] for r in sorted(ranked, key=lambda r: r[:2], reverse=True)[:3]]


class Policy:
    def __init__(self, search, state, rng, target, train, age, cells):
        self.search, self.rng, self.target = search, rng, target
        self.train, self.age, self.cells = train, age, cells
        self.limits = search.limits
        self.costs = search.limits["spells"]
        self.goals = spells.targets(target)
        self.champions = state.get("champions", [])
        self.openings = state.get("openings", [])
        self.operations = Counter()
        self.wins = Counter()
        self.donors = defaultdict(list)
        self.zone_trials = 0
        self.weight = getattr(search, "reinforce_weight", 2)
        self.drops = [Counter(), Counter()]
        self.zones = {0: cells}

    def reachable(self, mask):
        if mask not in self.zones:
            dead = frozenset(i for i in range(mask.bit_length()) if mask & (1 << i))
            self.zones[mask] = self.search.after_cells(self.target, dead)
        return self.zones[mask]

    def fresh(self, pair, chaos):
        return [spells.edit(self.rng, r, self.limits, self.goals, "init", chaos=chaos) for r in pair]

    def prepare(self, islands, parents):
        self.counts = allocate(self.rng, islands)
        # Ten dedicated spell trials, distributed across all standard islands.
        self.extra_spell = self.rng.choice([i for i, n in enumerate(self.counts[:9]) if n > 2])
        self.parents = parents

    def children(self, i, island, leaders, fresh, fill_wave, refine):
        rng, cfg = self.rng, self.search.cfg
        params = cfg["cycle"]
        history = island.get("operators", {})
        chaos = i == 9
        scale = (2 if island.get("stall", 0) >= 25 else 1) * (2 if i == 2 else 1)
        children, labels = [], []
        for j in range(self.counts[i]):
            parent = leaders[j % len(leaders)]
            pair = parent[3]
            wave = rng.randrange(2)
            donor_index = rng.choice([k for k in range(len(self.parents)) if k != i])
            donor = rng.choice(self.parents[donor_index])[3]
            if chaos and j == 0:
                op, child = "random", fresh(i, j)
            elif chaos and j == 1:
                op = "radical"
                child = pair.copy()
                child[wave] = fresh(i, j)[wave]
                child[1-wave] = donor[1-wave]
            elif j == 0 or chaos or (i == self.extra_spell and j == self.counts[i]-1):
                op = pick(rng, history, spells.OPS)
                child = pair.copy()
                for k in (range(2) if op == "joint" else [wave]):
                    child[k] = spells.edit(rng, pair[k], self.limits, self.goals, op, donor[k], chaos)
            elif j == 1 and i == 0 and self.age <= 20 and self.champions:
                op = "champion"
                champion = rng.choice(self.champions[-3:])
                child = refine(rng, champion)
            elif j == 1 and (i == 3 or self.age % 20 == 0):
                op = "cross"
                child = pair.copy()
                child[wave] = donor[wave]
            elif j == 1 and i in (1, 2):
                # Compare the same opening with two independent follow-ups.
                op = "opening"
                source = self.openings[0] if self.openings else self.parents[0][0][3][0]
                child = [source, pair[1]]
            elif j == 1 and island.get("steady"):
                op = "stability"
                child = refine(rng, island["steady"])
            else:
                choices = ["first", "second", "both", "redeploy"]
                if getattr(self.search, "after_cells", None) and hasattr(self.search.arena, "training_histories"):
                    choices += ["reinforce1", "reinforce2"]
                    traces = self.search.arena.training_histories(self.target, pair, self.train)
                    # Duplicate only feasible options. Keep the original draw and fallback for A/B.
                    if self.weight == 2 and traces:
                        for k, recipe in enumerate(pair):
                            times = {recipe["orders"][n]["at"] for n in drops.units(recipe, self.costs)}
                            histories = [t[k] for t in traces]
                            if any(opened_at(histories, self.reachable, at) for at in sorted(times) if at > 0):
                                choices.append(f"reinforce{k+1}")
                if leaders[0][2] or leaders[0][0][1] >= 95:
                    choices += ["local", "local", "second"]
                op = pick(rng, history, choices)
                moved = None
                if op in ("reinforce1", "reinforce2"):
                    wave = 0 if op == "reinforce1" else 1
                    moved = reinforce(rng, pair[wave], self.costs, [t[wave] for t in traces], self.reachable)
                    if moved is None:
                        op = "redeploy"
                if moved is not None:
                    child = pair.copy()
                    child[wave] = moved
                elif op == "redeploy":
                    child = pair.copy()
                    child[wave] = army_genome.redeploy(rng, pair[wave], self.limits, self.cells)
                elif op == "local":
                    parent = leaders[0]
                    child = refine(rng, parent[3])
                else:
                    child = pair.copy()
                    for k in {"first": (0,), "second": (1,), "both": (0, 1)}[op]:
                        child[k] = army_genome.mutate(
                            rng, pair[k], self.limits, cfg["army_mutation"], params["time"]*scale,
                            params["distance"]*scale, min(1, params["share"]*scale), self.cells, parent[1][k])
            # Test expanded deployment only with a known, unchanged first wave.
            if op == "second" and rng.random() < .4:
                self.zone_trials += 1
                available = training_zone(self.search, self.target, pair[0], self.train, self.cells)
                if available:
                    child[1] = advance(rng, child[1], self.costs, available)
                    op = "advance"
            for k, recipe in enumerate(child):
                if recipe is pair[k] and not chaos:
                    continue
                recipe = fill_wave(rng, recipe, self.limits)
                if op in ("first", "second", "both", "champion", "local", "advance", "stability"):
                    # Refill only changed spell sets, without moving troops.
                    before = [o for o in pair[k]["orders"] if o["card"] in self.costs]
                    after = [o for o in recipe["orders"] if o["card"] in self.costs]
                    if before != after:
                        recipe = spells.edit(rng, recipe, self.limits, self.goals,
                                             "timing" if op not in ("champion", "local", "stability") else "fill")
                child[k] = recipe
            if (op in spells.OPS and not chaos and child[0] is pair[0] and child[1] is not pair[1]
                    and any(o["card"] == "Lightning" and o["at"] == 0 for o in child[1]["orders"])
                    and rng.random() < .7):
                outcomes = [self.search.arena.first_attack(self.target, pair[0], s)["remaining"]
                            for s in self.train]
                child[1] = spells.finish_target(child[1], self.goals, outcomes)
            self.donors[i].append(donor_index if op in ("cross", "radical", "crossover") else None)
            labels.append((op, parent))
            self.operations[op] += 1
            children.append(child)
        return children, labels

    def observe(self, op, parent, child):
        """Count changed troop commands per training seed, including cached evaluations."""
        if op not in ("reinforce1", "reinforce2"):
            return
        k = int(op[-1]) - 1
        counts = self.drops[k]
        before = Counter(digest(o) for o in parent[k]["orders"])
        changed = set()
        for i, order in enumerate(child[k]["orders"]):
            key = digest(order)
            before[key] -= 1
            if before[key] < 0 and order.get("late") and order["card"] not in self.costs:
                changed.add(i)
        for zones, observed, rejected in self.search.arena.training_drops(self.target, child, self.train):
            history = zones[k]
            for i in changed.intersection(observed[k]):
                order = child[k]["orders"][i]
                counts["attempts"] += 1
                if i in rejected[k]:
                    counts["rejected"] += 1
                elif history and order["at"] in history:
                    if (not drops.inside(order, self.reachable(history[0]))
                            and drops.inside(order, self.reachable(history[order["at"]]))):
                        counts["opened"] += 1

    def metrics(self, population):
        fields = []
        for k in (0, 1):
            sets = {tuple(sorted(o["card"] for o in p[k]["orders"] if o["card"] in self.costs))
                    for p in population}
            fields.append(f"unique_spells{k+1}={len(sets)}/{len(population)}")
        fields.append(f"unique_openings={len({digest(p[0]['orders']) for p in population})}/{len(population)}")
        fields.append("operators=" + (",".join(f"{k}:{n}" for k, n in self.operations.items()) or "-"))
        fields.append("operator_wins=" + (",".join(f"{k}:{self.wins[k]}" for k in self.operations) or "-"))
        fields.append(f"zone_trials={self.zone_trials}")
        fields.append(f"reinforce_weight={self.weight}")
        for k, counts in enumerate(self.drops, 1):
            fields.append(f"opened{k}={counts['opened']}/{counts['attempts']}")
            fields.append(f"reinforce_rejected{k}={counts['rejected']}")
        return " ".join(fields)
