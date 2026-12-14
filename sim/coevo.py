"""Коэволюция базы и атаки (одна атака на район). Чистая логика без движка: запуск - sim/coevolve.py."""
import json
import random
from concurrent.futures import ThreadPoolExecutor

import layout
import placement_brute

TRAIN_SEED = placement_brute.SEED
CHECK_SEED = 100_000  # отложенная панель: в отборе не участвует
CHILD_TRIES = 200


def key(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def replace_items(document, items):
    """Тот же документ с другим списком объектов."""
    if "project" in document:
        return {**document, "project": replace_items(document["project"], items)}
    if "boards" in document:
        return {**document, "boards": [{**document["boards"][0], "items": items}]}
    return {**document, "board": {**document["board"], "items": items}}


# --- база ---

def mutate_base(rng, document, radius, changes):
    """Валидная соседняя база с тем же набором объектов. Стены не двигаются."""
    catalog = layout.definitions()
    _, items, _ = layout.board_of(document)
    movable = [i for i, item in enumerate(items) if item["key"] != "Wall"]
    size = {i: (catalog[items[i]["key"]]["width"], catalog[items[i]["key"]]["height"]) for i in movable}
    for _ in range(CHILD_TRIES):
        child = [dict(item) for item in items]
        for _ in range(rng.randint(1, changes)):
            i = rng.choice(movable)
            roll = rng.random()
            peers = [j for j in movable if size[j] == size[i] and items[j]["key"] != items[i]["key"]]
            modes = layout.MODES.get(child[i]["key"])
            if roll < 0.3 and peers:  # обмен местами
                j = rng.choice(peers)
                child[i]["x"], child[j]["x"] = child[j]["x"], child[i]["x"]
                child[i]["y"], child[j]["y"] = child[j]["y"], child[i]["y"]
            elif roll < 0.4 and modes:  # направление/режим ловушки
                child[i]["mode"] = rng.choice([m for m in modes if m != child[i].get("mode")])
            else:  # сдвиг, изредка перенос в любое место
                reach = 49 if rng.random() < 0.1 else radius
                child[i]["x"] += rng.randint(-reach, reach)
                child[i]["y"] += rng.randint(-reach, reach)
        if child != items and not layout.validate(replace_items(document, child)):
            return replace_items(document, child)
    return None


# --- атака ---

def mutate_attack(rng, recipe, time_jitter, placement_jitter, share):
    genome = placement_brute.mutate(rng, placement_brute.zero_genome(recipe), time_jitter, placement_jitter, share)
    return placement_brute.apply(recipe, genome)


def repair(recipe, items, reference_items, spells):
    """Переносит высадки, которые перекрыла именно мутация базы, в ближайшую свободную точку.

    Без этого база «защищается», накрывая зданиями заданные точки рецепта. Точки, закрытые уже на
    исходной базе, не трогаются: они рассчитаны на расширение зоны по ходу боя.
    """
    red = layout.red_zone(items)
    fresh = red - layout.red_zone(reference_items)
    if not fresh:
        return recipe
    free, orders = None, []
    for order in recipe["orders"]:
        x, y = order["x"], order["y"]
        if order["card"] not in spells and (int(x + 0.5), int(y + 0.5)) in fresh:
            if free is None:
                free = free_cells(recipe["district"], red)
            _, px, py = min(
                (((px - x) ** 2 + (py - y) ** 2, px, py)
                 for px, py in ((round(max(i - 0.5, min(x, i + 0.4)), 1), round(max(j - 0.5, min(y, j + 0.4)), 1))
                                for i, j in free)))
            order = {**order, "x": max(0, px), "y": max(0, py)}
        orders.append(order)
    return {**recipe, "orders": orders}


def free_cells(district, red):
    slug = layout.DISTRICTS[district][0]
    cells = layout.read_json(layout.ROOT / f"district_topologies/{slug}_topology.json")["map"]["cells"]
    return [(x, y) for x in range(50) for y in range(50)
            if (x, y) not in red and cells[y][x] in ("grass", "deployment_zone")]


# --- оценка ---

class Arena:
    """score(document, recipe, seed) -> (звёзды, %, -отказы, -HP). Движок детерминирован, поэтому кэш."""

    def __init__(self, score, reference, spells, workers):
        self.score, self.reference, self.spells = score, reference, spells
        self.threads = ThreadPoolExecutor(workers)
        self.cache, self.errors, self.battles = {}, 0, 0

    def table(self, bases, attacks, seeds):
        """[база][атака] -> агрегат по панели seed или None, если хоть один бой не состоялся."""
        _, reference_items, _ = layout.board_of(self.reference)
        plan, jobs = [], {}
        for document in bases:
            _, items, _ = layout.board_of(document)
            row = []
            for attack in attacks:
                fixed = repair(attack, items, reference_items, self.spells)
                keys = [(key(items), key(fixed["orders"]), seed) for seed in seeds]
                for k, seed in zip(keys, seeds):
                    if k not in self.cache and k not in jobs:
                        jobs[k] = self.threads.submit(self.score, document, fixed, seed)
                row.append(keys)
            plan.append(row)
        for k, job in jobs.items():
            try:
                self.cache[k] = tuple(job.result())
                self.battles += 1
            except Exception as error:
                self.errors += 1
                if self.errors > 20:
                    raise RuntimeError("слишком много сбоев движка") from error
        return [[placement_brute.aggregate([self.cache[k] for k in keys])
                 if all(k in self.cache for k in keys) else None for keys in row] for row in plan]


def base_score(results):
    """Меньше - лучше для базы: сначала лучшая из атак, затем средняя. Отказы базе не засчитываются."""
    strength = [(r[0], r[1], r[5]) for r in results]
    return (*max(strength), *(sum(column) / len(column) for column in zip(*strength)))


def unique(recipes):
    return list({key(r["orders"]): r for r in recipes}.values())


# --- цикл ---

def new_state(base, recipes, config):
    return {"config": config, "generation": 0, "reference": base, "base": base,
            "initial": unique(recipes), "attacks": unique(recipes), "hall": [], "history": []}


def step(state, arena):
    """Одно поколение: атаки подстраиваются под базу, затем база - под лучшие атаки."""
    config = state["config"]
    rng = random.Random(f"{config['seed']}:{state['generation']}")
    seeds = [TRAIN_SEED + i for i in range(config["seeds"])]
    base = state["base"]

    children = [mutate_attack(rng, rng.choice(state["attacks"]), config["time_jitter"],
                              config["placement_jitter"], config["share"])
                for _ in range(config["attack_children"])]
    pool = unique(state["attacks"] + children)
    scored = [(result, recipe) for result, recipe in zip(arena.table([base], pool, seeds)[0], pool) if result]
    scored.sort(key=lambda pair: (pair[0], key(pair[1]["orders"])), reverse=True)
    elite = [recipe for _, recipe in scored[:config["elite"]]]

    opponents = unique(state["initial"] + state["hall"] + elite)
    bases = [base]
    for _ in range(config["base_children"]):
        child = mutate_base(rng, base, config["radius"], config["changes"])
        if child:
            bases.append(child)
    rows = arena.table(bases, opponents, seeds)
    ranked = [(base_score(row), index) for index, row in enumerate(rows) if all(row)]
    if not rows[0] or not all(rows[0]):
        raise RuntimeError("текущая база не оценена: бой не состоялся")
    best, index = min(ranked)  # при равенстве остаётся текущая (index 0)

    state["base"] = bases[index]
    state["attacks"] = elite
    state["hall"] = unique(state["hall"] + elite[:1])[-config["hall"]:]
    state["generation"] += 1
    record = {"generation": state["generation"], "changed": index != 0,
              "worst_stars": best[0], "worst_percent": best[1], "mean_percent": best[4],
              "rejected": -scored[0][0][2]}
    state["history"].append(record)
    return record


def check(state, arena, seeds):
    """Исходная и текущая базы против одних и тех же атак на отложенных seed."""
    panel = [CHECK_SEED + i for i in range(seeds)]
    opponents = unique(state["initial"] + state["hall"] + state["attacks"])
    rows = arena.table([state["reference"], state["base"]], opponents, panel)
    report = {}
    for name, row in zip(("reference", "current"), rows):
        if not all(row):
            raise RuntimeError("проверка не состоялась: сбой боя")
        score = base_score(row)
        report[name] = {"worst_stars": score[0], "worst_percent": score[1],
                        "mean_stars": score[3], "mean_percent": score[4]}
    return {"seeds": panel, "attacks": len(opponents), **report}
