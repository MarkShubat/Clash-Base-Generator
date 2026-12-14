#!/usr/bin/env python3
"""Убирает отклонённые высадки и фиксирует эталон атаки (запускать через bash sim/fix_drops.sh).

Берёт лучший из переданных рецептов, чинит отказы по одному, начиная с самого раннего (соседние точки и
небольшие задержки, проверка боем), затем проверяет результат на независимых seed. При 0 отказов там
сохраняет эталон в scenarios/<район>/baseline/.
"""
import argparse
import gzip
import hashlib
import json
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))
import coevo  # noqa: E402
import brute  # noqa: E402
import coevolve  # noqa: E402
import layout  # noqa: E402
import run_attack as attack  # noqa: E402

PANEL_SEED, CHECK_SEED = 1284, 200_000
RADII = (0.3, 0.7, 1.2, 2, 3, 4.5, 6, 8, 11)
DELAYS = (20, 60, 120, 200, 400)  # тики по 50 мс; раньше исходного времени не сдвигаем
BATCH = 8


class Panel:
    """Бои рецепта по набору seed; одинаковые бои не повторяются."""

    def __init__(self, battle, workers):
        self.battle, self.threads, self.cache = battle, ThreadPoolExecutor(workers), {}

    def run(self, recipes, seeds):
        """[рецепт][seed] -> (звёзды, %, отклонённые номера в recipe["orders"], HP)."""
        jobs = {}
        for recipe in recipes:
            for seed in seeds:
                k = (coevo.key(recipe["orders"]), seed)
                if k not in self.cache and k not in jobs:
                    jobs[k] = self.threads.submit(self._one, recipe, seed)
        for k, job in jobs.items():
            self.cache[k] = job.result()
        return [[self.cache[coevo.key(r["orders"]), s] for s in seeds] for r in recipes]

    def _one(self, recipe, seed):
        # движок требует неубывающий at; номера отказов переводим обратно в порядок рецепта
        order = sorted(range(len(recipe["orders"])), key=lambda i: recipe["orders"][i]["at"])
        ordered = {**recipe, "orders": [recipe["orders"][i] for i in order]}
        stars, percent, rejected, left = self.battle(ordered, seed)
        return stars, percent, tuple(sorted(order[i] for i in rejected)), left


def summary(results):
    count = len(results)
    return (sum(r[0] for r in results) / count, sum(r[1] for r in results) / count,
            sum(len(r[2]) for r in results) / count)


def rank(results):
    stars, percent, rejected = summary(results)
    return stars, percent, -rejected


def first_rejected(recipe, results):
    """Самый ранний отказ хотя бы на одном seed: (at, номер) или None."""
    found = {(recipe["orders"][i]["at"], i) for r in results for i in r[2]}
    return min(found) if found else None


def alternatives(recipe, index, cells):
    """Замены одной высадки, от меньших изменений к большим."""
    original = recipe["orders"][index]
    x, y, at = original["x"], original["y"], original["at"]
    points, seen = [(0.0, x, y)], {(x, y)}
    for radius in RADII:
        for turn in range(8):
            px = round(x + radius * math.cos(turn * math.pi / 4), 1)
            py = round(y + radius * math.sin(turn * math.pi / 4), 1)
            if 0 <= px <= 49 and 0 <= py <= 49 and (px, py) not in seen \
                    and cells[int(py + 0.5)][int(px + 0.5)] in ("grass", "deployment_zone"):
                seen.add((px, py))
                points.append((radius, px, py))
    changes = sorted((radius + delay / 40, delay, px, py)
                     for radius, px, py in points for delay in (0, *DELAYS)
                     if (radius or delay) and at + delay <= attack.LAST)
    for _, delay, px, py in changes:
        orders = list(recipe["orders"])
        orders[index] = {**original, "x": px, "y": py, "at": at + delay}
        yield {**recipe, "orders": orders}


def fix(recipe, panel, seeds, cells, report=print):
    """(рецепт, None) без отказов на панели или (рецепт, номер), если высадку исправить не удалось."""
    for _ in range(20 * len(recipe["orders"])):
        target = first_rejected(recipe, panel.run([recipe], seeds)[0])
        if target is None:
            return recipe, None
        at, index = target
        options = alternatives(recipe, index, cells)
        chosen = None
        while chosen is None:
            batch = [option for _, option in zip(range(BATCH), options)]
            if not batch:
                return recipe, index
            passed = []
            for option, results in zip(batch, panel.run(batch, seeds)):
                left = first_rejected(option, results)
                if left is None or left > (at, index):
                    passed.append((rank(results), option))
            if passed:  # из равно близких замен - с лучшим боем
                chosen = max(passed, key=lambda pair: pair[0])[1]
        old, new = recipe["orders"][index], chosen["orders"][index]
        report(f"#{index + 1} {old['card']}: ({old['x']},{old['y']}) t{old['at']} -> "
               f"({new['x']},{new['y']}) t{new['at']}")
        recipe = chosen
    raise RuntimeError("исправление не сходится")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recipes", nargs="+", type=Path)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=8, help="seed для подбора")
    parser.add_argument("--check-seeds", type=int, default=32, help="независимые seed для проверки")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    args = parser.parse_args()
    if min(args.seeds, args.check_seeds, args.workers) < 1:
        parser.error("счётчики должны быть положительными")

    base = layout.read_json(args.base)
    problems = layout.validate(base)
    if problems:
        sys.exit("база невалидна: " + "; ".join(problems[:3]))
    recipes = [layout.read_json(p) for p in args.recipes]

    engine = Path(os.environ["ENGINE"])
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(engine / "tools/village-viewer"), str(engine / "tools/clash-replay")]
    import serve
    from composition_library import local_catalogues

    attack.allow_fractions(serve.native_trial)
    library = local_catalogues(attack.NoPortraits())["capital"]
    cards = attack.resolve_cards(library)
    board = layout.engine_board(base)
    slug = layout.DISTRICTS[board["board"]["id"]][0]
    cells = layout.read_json(ROOT / f"district_topologies/{slug}_topology.json")["map"]["cells"]
    command = serve.linux_worker_command(archive=Path(os.environ["CLASH_TRIAL_RUNTIME"]), bundle=serve.PREPARED_BUNDLE)
    seeds = [PANEL_SEED + i for i in range(args.seeds)]
    check = [CHECK_SEED + i for i in range(args.check_seeds)]

    with serve.ReplayPool(args.workers, worker_command=command) as pool:
        battle = coevolve.engine_battle(serve, pool, library, cards)
        panel = Panel(lambda recipe, seed: battle(base, recipe, seed), args.workers)
        scored = panel.run(recipes, seeds)
        best = max(range(len(recipes)), key=lambda i: rank(scored[i]))
        stars, percent, rejected = summary(scored[best])
        print(f"старт: {args.recipes[best].name} | {stars:.2f}* {percent:.1f}% | отказов {rejected:.2f}")

        recipe, failed = fix(recipes[best], panel, seeds, cells)
        recipe = {**recipe, "name": "gq_baseline", "orders": sorted(recipe["orders"], key=lambda o: o["at"])}
        folder = ROOT / "data/interim/fix_drops"
        coevolve.save(folder / "scenario.json", recipe)
        if failed is not None:
            order = recipes[best]["orders"][failed]
            print(f"не исправлена высадка #{failed + 1} {order['card']} ({order['x']},{order['y']}) t{order['at']}; "
                  f"частичный рецепт: {(folder / 'scenario.json').relative_to(ROOT)}")
            sys.exit(1)

        results = panel.run([recipe], check)[0]
        stars, percent, rejected = summary(results)
        clean = sum(not r[2] for r in results)
        print(f"подбор ({len(seeds)} seed): отказов 0 | независимые ({len(check)} seed): без отказов {clean}, "
              f"{stars:.2f}* {percent:.1f}%, отказов {rejected:.2f}, "
              f"3* на {sum(r[0] == 3 for r in results)}")
        document = {
            "base": args.base.name, "base_sha256": hashlib.sha256(args.base.read_bytes()).hexdigest(),
            "selection_seeds": seeds,
            "check": {str(s): {"stars": r[0], "percent": r[1], "rejected": list(r[2]), "hp_left": r[3]}
                      for s, r in zip(check, results, strict=True)},
        }
        coevolve.save(folder / "report.json", document)
        if clean != len(check):
            print(f"эталон не сохранён; повторить с бóльшим --seeds (сейчас {args.seeds})")
            sys.exit(1)

        request = attack.request_for(board, recipe, cards, quiet=True)
        spans = attack.windows(request["orders"]) + [(attack.LAST - attack.WINDOW, attack.LAST)]
        replay = [serve.native_trial.simulate(
            brute.Seeded(pool, check[0]), {**request, "from": a, "until": b},
            serve.village_editor.catalogue()[0], {"capital": library}, serve.DATABASE, serve.TEMPLATE)
            for a, b in spans]

    target = ROOT / f"scenarios/{slug}/baseline"
    coevolve.save(target / "base.json", base)
    coevolve.save(target / "scenario.json", recipe)
    coevolve.save(target / "report.json", document)
    with gzip.open(target / f"replay_seed{check[0]}.json.gz", "wt", encoding="utf-8") as out:
        json.dump(replay, out)
    print(f"эталон сохранён: {target.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
