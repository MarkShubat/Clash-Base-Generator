"""Defense curriculum. Compare fixed recipes on common seeds and verify on unseen seeds."""
from concurrent.futures import ThreadPoolExecutor
import random

import base_genome
import defense_islands
import drops
import layout
import pair_meta
import storage
from pair_arena import digest

TRAIN = range(50_000_000, 50_000_003)
DEFAULTS = dict(mode="adaptive", objective="clear", target=87, tolerance=3,
                patience=20, focus="all", sequence=list(pair_meta.NAMES), islands=False)


def configure(state, overrides):
    old = state.get("defense", {})
    cfg = {**DEFAULTS, **old, **{k: v for k, v in overrides.items() if v is not None}}
    if not 0 < cfg["target"] < 100 or not 0 <= cfg["tolerance"] <= 100 or cfg["patience"] < 1:
        raise ValueError("Проверьте порог, допуск и лимит стагнации")
    if cfg["mode"] == "sequential" and not cfg["sequence"]:
        raise ValueError("Укажите порядок стратегий")
    for name in [cfg["focus"], *cfg["sequence"]]:
        if name in (*pair_meta.NAMES, "all", "hall", "baseline", "champions"):
            continue
        prefix, _, number = name.partition(":")
        if not (prefix == "champion" and number.isdecimal()
                and 1 <= int(number) <= len(state.get("champions", []))):
            raise ValueError(f"Неизвестная стратегия или номер чемпиона {name}")
    if cfg != old:
        if cfg["islands"] != old.get("islands") or cfg["mode"] != old.get("mode"):
            state.pop("defense_island_age", None)
        state.pop("defense_stage", None)
        if cfg["sequence"] != old.get("sequence"):
            state["sequence_index"] = 0
        if cfg["objective"] != old.get("objective", "clear"):
            state.pop("defense_operators", None)
            for key in ("peak", "openings", "damage_stagnation"):
                state.pop(key, None)
            state["stagnation"] = 0
            if state.get("islands"):
                state["islands"] = [dict(pairs=i["pairs"]) for i in state["islands"]]
    state["defense"] = cfg


def panel(search, state):
    # Freeze two opening variants per family, independent of drifting attack islands.
    if "recipes" not in state:
        rng = random.Random(f"defense/{state['seed']}")
        base = state["bases"][0]
        cells = search.cells(base)
        state["recipes"] = {name: [pair_meta.seed_pair(search, rng, base, cells, name, i)
                                   for i in (0, 3)] for name in pair_meta.NAMES}
    groups = dict(state["recipes"], baseline=[search.baseline], hall=state["hall"])
    groups.update({f"champion:{i}": [pair] for i, pair in enumerate(state.get("champions", []), 1)})
    return groups


def profile(groups, rows):
    result = {}
    it = iter(rows)
    for name, pairs in groups.items():
        section = [next(it) for _ in pairs]
        result[name] = dict(damage=max(r[0][1] for r in section),
                            clear=max(r[2] for r in section),
                            stars=max(r[0][4] for r in section),
                            two=max(r[0][5] for r in section),
                            rejected=sum(r[0][0] < 0 for r in section))
    return result


def danger(p, tournament):
    return (p["stars"], p["damage"]) if tournament else (p["clear"], p["damage"])


def choose(cfg, stats, index):
    if cfg["mode"] == "manual":
        return cfg["focus"]
    if cfg["mode"] == "sequential":
        return cfg["sequence"][index % len(cfg["sequence"])]
    return max(stats, key=lambda k: danger(stats[k], cfg["objective"] == "tournament"))


def passed(p, cfg):
    return not p["rejected"] and meets_target(p, cfg)


def meets_target(p, cfg):
    if cfg["objective"] == "tournament":
        return p["two"] == 0
    return p["clear"] < 2/3 and p["damage"] <= cfg["target"]


def regressions(stats, memory, tolerance):
    penalty = 0
    for name, ref in memory.items():
        p = stats[name]
        penalty += max(0, p["damage"] - ref.get("damage", 100) - tolerance)
        penalty += 100 * (p["two"] > ref.get("two", 1) or p["clear"] > ref.get("clear", 1))
        penalty += 100 * bool(p["rejected"])
    return penalty


def remember(stats, memory, cfg):
    updated = {k: v.copy() for k, v in memory.items()}
    for name, p in stats.items():
        if name == "hall" or not passed(p, cfg):
            continue
        ref = updated.setdefault(name, {})
        keys = ("two",) if cfg["objective"] == "tournament" else ("damage", "clear")
        for key in keys:
            ref[key] = min(ref.get(key, p[key]), p[key])
    return updated


def evaluate(base, groups, batch, seeds, tournament):
    rows = batch(base, [p for pairs in groups.values() for p in pairs], seeds)
    stats = profile(groups, rows)
    def threat(r):
        return (r[0][4] if tournament else r[2], r[0][1], r[0][3], r[0][2])
    worst = max(rows, key=threat)
    unique = {digest(r[3]): r for r in rows}
    return dict(base=base, profile=stats, score=worst[0], pair=worst[3], verified=worst[2],
                full=sum(r[2] for r in unique.values()) / len(unique))


def selection(record, focus, memory, cfg):
    stats = record["profile"]
    t = cfg["objective"] == "tournament"
    risks = {k: danger(p, t) for k, p in stats.items()}
    worst = max(risks.values())
    # Once a focus meets its target, promote progress on the remaining opponents.
    names = ([k for k in risks if k.startswith("champion:")] if focus == "champions"
             else [focus] if focus in risks else list(risks))
    primary = max((risks[k] for k in names), default=worst)
    done = all(passed(stats[k], cfg) for k in names)
    return (regressions(stats, memory, cfg["tolerance"]),
            sum(p["rejected"] for p in stats.values()), int(not done),
            *(worst if done else primary), *worst, sum(v[1] for v in risks.values()),
            record["score"][3], record["score"][2])


def mutate(search, state, base, rng):
    params = search.cfg["cycle"]
    cfg = search.cfg
    if state["defense"]["mode"] != "adaptive":
        return base_genome.mutate(rng, base, params["radius"], params["changes"], cfg), None
    # Pick a single operator per child so credit goes to the actual mutation.
    history = state.get("defense_operators", {})
    original = cfg["base_mutation"]
    weights = dict(original["weights"], cluster=2)
    for name, prior in weights.items():
        wins, attempts = history.get(name, (0, 0))
        weights[name] = prior * (.15 + (wins + 1) / (attempts + 4))
    op = rng.choices(list(weights), list(weights.values()))[0]
    local = dict(cfg, base_mutation=dict(original, weights={op: 1}))
    return base_genome.mutate(rng, base, params["radius"], params["changes"], local), op


def step(search, state, rng, batch):
    cfg = state["defense"]
    tournament = cfg["objective"] == "tournament"
    groups = panel(search, state)
    memory = state.get("protection", {})
    stage = state.get("defense_stage", {})
    parents = state["bases"]
    params = search.cfg["cycle"]
    bases = parents.copy()
    attempts = []
    split = cfg["islands"] and cfg["mode"] == "adaptive" and len(parents) >= 3
    age = state.get("defense_island_age", 0)
    def local(base):
        return mutate(search, state, base, rng)
    proposals = (defense_islands.propose(search, parents, rng, age, local) if split
                 else map(local, parents))
    children = []
    for i, (child, op) in enumerate(proposals):
        valid = child and len(search.cells(child)) >= search.cfg["min_deploy_cells"]
        children.append(len(bases) if valid else None)
        if op:
            attempts.append((op, i, len(bases) if valid else None))
        if valid:
            bases.append(child)
    if cfg["islands"] and not split and len(parents) > 1:
        child = base_genome.crossover(rng, parents[0], rng.choice(parents[1:]), search.cfg)
        if child and len(search.cells(child)) >= search.cfg["min_deploy_cells"]:
            bases.append(child)
    records = [evaluate(b, groups, batch, TRAIN, tournament) for b in bases]
    index = state.get("sequence_index", 0)
    focus = stage.get("focus") or choose(cfg, records[0]["profile"], index)
    priority = "all" if split else focus
    results = [(selection(r, priority, memory, cfg), r) for r in records]
    if attempts:
        history = {k: [a*.95, b*.95] for k, (a, b) in state.get("defense_operators", {}).items()}
        for op, parent, child in attempts:
            wins, n = history.get(op, (0, 0))
            history[op] = [wins + int(child is not None and results[child][0] < results[parent][0]), n+1]
        state["defense_operators"] = history
    results.sort(key=lambda item: item[0])
    key, best = results[0]
    stats = best["profile"]
    if split:
        state["bases"] = defense_islands.survivors(
            records, children, best, age, rng, lambda r: selection(r, "all", {}, cfg))
        state["defense_island_age"] = age + 1
    else:
        # Keep a protected leader, an unrestricted explorer and optionally a rotating specialist.
        survivors = [best]
        remaining = [r for _, r in results[1:]]
        if cfg["islands"] and remaining and params["bases"] >= 3:
            name = pair_meta.NAMES[state["generation"] % len(pair_meta.NAMES)]
            specialist = min(remaining, key=lambda r: selection(r, name, {}, cfg))
            survivors.append(specialist)
            remaining.remove(specialist)
        if remaining and params["bases"] > 1:
            explorer = min(remaining, key=lambda r: selection(r, focus, {}, cfg))
            survivors.append(explorer)
            remaining.remove(explorer)
        state["bases"] = [r["base"] for r in (survivors + remaining)[:params["bases"]]]
    previous = tuple(stage["best"]) if "best" in stage else selection(records[0], priority, memory, cfg)
    stall = stage.get("stall", 0) + 1 if key >= previous else 0
    state["defense_stage"] = dict(focus=focus, best=list(key), stall=stall)
    best.update(focus=focus, objective=cfg["objective"], generation=state["generation"])
    held = key[0] == 0 and all(passed(p, cfg) for p in stats.values())
    # Do not let an unchanged layout roll fresh validation seeds until it passes.
    failed = stage.get("failed", [])
    identity = digest(best["base"]).hex()
    held = held and identity not in failed
    if held:
        start = 60_000_000 + 3 * state["generation"]
        check = evaluate(best["base"], groups, batch, range(start, start+3), tournament)
        best.update(validation=check["profile"], validation_start=start)
        held = all(passed(p, cfg) for p in check["profile"].values())
        if not held:
            failed = [*failed, identity]
    event = "held" if held else "stalled" if stall >= cfg["patience"] else "-"
    rejected = [name for name, row in stats.items() if row["rejected"]]
    # A fixed reference cannot adapt to this layout. Hand control back without
    # certifying the defense or learning protection from an incomplete panel.
    if (cfg["mode"] == "adaptive" and rejected == ["baseline"] and key[0] == 0
            and all(meets_target(row, cfg) for row in stats.values())):
        event = "baseline_rejected"
    elif cfg["mode"] == "adaptive" and passed(stats[focus], cfg) and not held:
        remaining = {k: p for k, p in stats.items() if not passed(p, cfg)}
        if remaining:
            if key[0] == 0:
                memory = remember({focus: stats[focus]}, memory, cfg)
                state["protection"] = memory
            state["defense_stage"] = dict(focus=choose(cfg, remaining, index), stall=stall)
    if failed:
        state["defense_stage"]["failed"] = failed
    if event != "-":
        if event != "baseline_rejected" and key[0] == 0 and identity not in failed:
            state["protection"] = remember(stats, memory, cfg)
        if cfg["mode"] == "sequential":
            state["sequence_index"] = index + 1
        state.pop("defense_stage")
        state.update(phase="ATTACK", phase_generation=0, cycle=state["cycle"]+1,
                     stagnation=0, peak=[])
    details = (f" focus={focus} worst_damage={max(p['damage'] for p in stats.values()):.2f}"
               f" worst_two={max(p['two'] for p in stats.values()):.3f} regression={key[0]}"
               f" defense_seed={TRAIN.start} validation_seed={best.get('validation_start', '-')}")
    details += f" rejected_groups={','.join(rejected) or '-'}"
    if split:
        origin = next(i for i, record in enumerate(records) if record is best)
        slot = origin if origin < len(parents) else children.index(origin)
        details += f" defense_island_age={age+1} winner_island={('elite', 'meta', 'explore')[min(slot, 2)]}"
        for i, name in enumerate(("meta", "explore"), 1):
            idx = children[i]
            damage = max(p["damage"] for p in records[idx]["profile"].values()) if idx is not None else "-"
            details += f" {name}_trial={damage}"
    return results, event, stall, len(bases)-len(parents), details


def save(folder, state, best, event):
    """Rank archives on the same permanent recipes, not the growing champion pool."""
    out = folder / "defense"
    storage.save_json(out / "latest.json", best)
    profile = best["profile"]
    fixed = [profile[name] for name in (*pair_meta.NAMES, "baseline")]
    ranks = dict(clear=max(danger(p, False) for p in fixed),
                 tournament=max(danger(p, True) for p in fixed),
                 universal=(max(p["two"] for p in fixed), max(p["clear"] for p in fixed),
                            max(p["damage"] for p in fixed)))
    for name in pair_meta.NAMES:
        ranks[name] = danger(profile[name], False)
    archive = state.setdefault("defense_records", {})
    if not any(p["rejected"] for p in fixed):
        for name, score in ranks.items():
            if name not in archive or list(score) < archive[name]:
                archive[name] = list(score)
                storage.save_json(out / f"best_{name}.json", best)
    if event in ("stalled", "held", "baseline_rejected"):
        storage.save_json(out / f"last_{event}.json", best)


def audit(search, folder, names, workers, start, samples):
    """Audit immutable snapshots on one common panel. No population writes."""
    state = layout.read_json(folder / "state.json")
    groups = panel(search, state)
    seeds = range(start, start + samples)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        def batch(base, pairs, seeds):
            cells = search.cells(base)
            fixed = [[drops.snap(r, cells, search.limits["spells"]) for r in p] for p in pairs]
            jobs = {}
            for pair in fixed:
                key = digest(pair)
                if key not in jobs:
                    jobs[key] = pool.submit(search.arena.evaluate, base, pair, seeds, stars=True)
            return [(*jobs[digest(pair)].result(), pair) for pair in fixed]

        for name in names:
            base = (state["bases"][0] if name == "current" else
                    layout.read_json(folder / "defense" / f"best_{name}.json")["base"])
            report = evaluate(base, groups, batch, seeds, False)
            report.update(generation=state["generation"], seed=start, samples=samples, groups=groups)
            out = folder / "audit" / f"defense_{state['generation']}_{name}_{start}_{samples}.json"
            storage.save_json(out, report)
            print(out, flush=True)
