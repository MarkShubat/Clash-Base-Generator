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
import zone  # noqa: E402

PANEL_SEED, CHECK_SEED = 1284, 200_000
RADII = (0.3, 0.7, 1.2, 2, 3, 4.5, 6, 8, 11)
DELAYS = (20, 60, 120, 200, 400)  # тики по 50 мс; раньше исходного времени не сдвигаем
EARLIER = (-600, -200, -60, 0)  # только для диагностики неисправимой высадки
BATCH = 8
NEAREST = 16  # ближайших клеток зоны в кандидатах, даже если они дальше RADII


class Panel:
    """Бои рецепта по набору seed; одинаковые бои не повторяются."""

    def __init__(self, battle, workers):
        self.battle, self.threads, self.cache = battle, ThreadPoolExecutor(workers), {}

    def run(self, recipes, seeds):
        """[рецепт][seed] -> (звёзды, %, отклонённые номера в recipe["orders"], HP, разрушенное)."""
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
        stars, percent, rejected, left, dead = self.battle(ordered, seed)
        return (stars, percent, tuple(sorted(order[i] for i in rejected)), left,
                {order[i]: value for i, value in dead.items()})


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


def alternatives(recipe, index, cells, open_cells=frozenset(), proven=()):
    """Замены одной высадки, от меньших изменений к большим; точки вне зоны (open_cells) - со штрафом.

    Зона посчитана на исходный тик, а к задержанному может расшириться, поэтому штраф с задержкой меньше.
    """
    original = recipe["orders"][index]
    x, y, at = original["x"], original["y"], original["at"]
    points = {(x, y), *proven}  # proven - где движок уже принимал высадки этого боя
    for radius in RADII:
        for turn in range(8):
            px = round(x + radius * math.cos(turn * math.pi / 4), 1)
            py = round(y + radius * math.sin(turn * math.pi / 4), 1)
            if 0 <= px <= 49 and 0 <= py <= 49:
                points.add((px, py))
    # зона может быть далеко (за стеной): ближайшие её клетки, точка - у края клетки со стороны исходной
    near = [(round(max(0, i - 0.5, min(x, i + 0.4)), 1), round(max(0, j - 0.5, min(y, j + 0.4)), 1))
            for i, j in open_cells]
    points.update(sorted(near, key=lambda p: (math.dist(p, (x, y)), p))[:NEAREST])
    changes = sorted(
        (math.dist((px, py), (x, y)) + delay / 40
         + (0 if (int(px + 0.5), int(py + 0.5)) in open_cells else 3 if delay else 10), delay, px, py)
        for px, py in points if cells[int(py + 0.5)][int(px + 0.5)] in ("grass", "deployment_zone")
        for delay in (0, *DELAYS)
        if (delay or (px, py) != (x, y)) and at + delay <= attack.LAST)
    for _, delay, px, py in changes:
        orders = list(recipe["orders"])
        orders[index] = {**original, "x": px, "y": py, "at": at + delay}
        yield {**recipe, "orders": orders}


def passes(recipe, results, target):
    """Высадка target=(исходный at, номер) принята на всех seed и ничего до неё не сломано."""
    left = first_rejected(recipe, results)
    return all(target[1] not in r[2] for r in results) and (left is None or left > target)


def proven_points(recipe, results):
    """Точки войск, принятых хотя бы на одном seed (ключи разрушенного есть только у высадок войск)."""
    return sorted({(recipe["orders"][i]["x"], recipe["orders"][i]["y"])
                   for r in results for i in r[4] if i not in r[2]})


def diagnose(recipe, index, panel, seed, proven):
    """Тот же отряд в проверенных точках, в исходный тик и раньше: место, время или что-то другое."""
    original = recipe["orders"][index]
    lines = []
    for shift in EARLIER:
        at = max(0, original["at"] + shift)
        probes = []
        for x, y in proven:
            orders = list(recipe["orders"])
            orders[index] = {**original, "x": x, "y": y, "at": at}
            probes.append({**recipe, "orders": orders})
        accepted = [p["orders"][index] for p, r in zip(probes, panel.run(probes, [seed])) if index not in r[0][2]]
        where = f", например ({accepted[0]['x']},{accepted[0]['y']})" if accepted else ""
        lines.append(f"t{at}: принято {len(accepted)} из {len(probes)} проверенных точек{where}")
    return lines


def fix(recipe, panel, seeds, cells, zone_at=lambda dead: frozenset(), report=print):
    """(рецепт, None) без отказов на панели или (рецепт, номер), если высадку исправить не удалось."""
    for _ in range(20 * len(recipe["orders"])):
        results = panel.run([recipe], seeds)[0]
        target = first_rejected(recipe, results)
        if target is None:
            return recipe, None
        index = target[1]
        old = recipe["orders"][index]
        failing = [seed for seed, r in zip(seeds, results) if index in r[2]]
        open_cells = zone_at(results[seeds.index(failing[0])][4].get(index, frozenset()))
        where = "в зоне" if (int(old["x"] + 0.5), int(old["y"] + 0.5)) in open_cells else "вне зоны"
        report(f"#{index + 1} {old['card']} ({old['x']},{old['y']}) t{old['at']}: отказ на {len(failing)} "
               f"из {len(seeds)} seed, по модели {where}; ищу замену")
        proven = proven_points(recipe, results)
        options = alternatives(recipe, index, cells, open_cells, proven)
        chosen, tried, alone = None, 0, 0
        while chosen is None:
            batch = [option for _, option in zip(range(BATCH), options)]
            if not batch:
                report(f"    замены нет: вариантов {tried}, из них принято на seed {failing[0]}: {alone} "
                       f"(но не на всей панели); клеток зоны на тике {len(open_cells)}")
                for line in diagnose(recipe, index, panel, failing[0], proven):
                    report("    " + line)
                return recipe, index
            # сначала дешёвый отсев на одном проблемном seed, затем вся панель
            screened = [option for option, r in zip(batch, panel.run(batch, failing[:1])) if index not in r[0][2]]
            tried, alone = tried + len(batch), alone + len(screened)
            passed = [(rank(r), option) for option, r in zip(screened, panel.run(screened, seeds))
                      if passes(option, r, target)]
            if passed:  # из равно близких замен - с лучшим боем
                chosen = max(passed, key=lambda pair: pair[0])[1]
        new = chosen["orders"][index]
        report(f"    -> ({new['x']},{new['y']}) t{new['at']}")
        recipe = chosen
    raise RuntimeError("исправление не сходится")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recipes", nargs="+", type=Path)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=8, help="seed для подбора")
    parser.add_argument("--check-seeds", type=int, default=32, help="независимые seed для проверки")
    parser.add_argument("--check-from", type=int, default=CHECK_SEED,
                        help="первый независимый seed; менять, если по прошлой проверке что-то правили")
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
    check = [args.check_from + i for i in range(args.check_seeds)]

    with serve.ReplayPool(args.workers, worker_command=command) as pool:
        battle = coevolve.engine_battle(serve, pool, library, cards)
        panel = Panel(lambda recipe, seed: battle(base, recipe, seed), args.workers)
        scored = panel.run(recipes, seeds)
        best = max(range(len(recipes)), key=lambda i: rank(scored[i]))
        stars, percent, rejected = summary(scored[best])
        print(f"старт: {args.recipes[best].name} | {stars:.2f}* {percent:.1f}% | отказов {rejected:.2f}")

        catalogue = serve.village_editor.catalogue()[0]

        def zone_at(dead):
            return zone.reachable(catalogue, board["board"], dead)

        # насколько модель зоны согласна с движком на стартовом рецепте
        checked = [(order, i, result) for result in scored[best] for i, dead in result[4].items()
                   for order in [recipes[best]["orders"][i]]]
        agree = sum(((int(o["x"] + 0.5), int(o["y"] + 0.5)) in zone_at(r[4][i])) == (i not in r[2])
                    for o, i, r in checked)
        print(f"модель зоны совпала с движком на {agree} из {len(checked)} высадок")

        recipe, failed = fix(recipes[best], panel, seeds, cells, zone_at)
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
            print(f"эталон не сохранён; повторить с бóльшим --seeds (сейчас {args.seeds}) и новым --check-from")
            sys.exit(1)

        request = attack.request_for(board, recipe, cards, quiet=True)
        spans = attack.windows(request["orders"]) + [(attack.LAST - attack.WINDOW, attack.LAST)]
        replay = [serve.native_trial.simulate(
            brute.Seeded(pool, check[0]), {**request, "from": a, "until": b},
            catalogue, {"capital": library}, serve.DATABASE, serve.TEMPLATE)
            for a, b in spans]

    target = ROOT / f"scenarios/{slug}/baseline"
    coevolve.save(target / "base.json", base)
    document["base"] = "base.json"
    document["base_sha256"] = hashlib.sha256((target / "base.json").read_bytes()).hexdigest()
    coevolve.save(target / "scenario.json", recipe)
    coevolve.save(target / "report.json", document)
    with gzip.open(target / f"replay_seed{check[0]}.json.gz", "wt", encoding="utf-8") as out:
        json.dump(replay, out)
    print(f"эталон сохранён: {target.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
