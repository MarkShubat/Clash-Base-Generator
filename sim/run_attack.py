#!/usr/bin/env python3
"""Атаки по нашей базе в движке (запускать через bash sim/run_attack.sh).

Без аргументов прогоняет все рецепты района на образцовой базе.
"""
import argparse
import json
import math
import os
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import layout  # noqa: E402
sys.path.insert(0, str(ROOT / "sim"))
import brute  # noqa: E402

BASE = ROOT / "examples/golem_quarry/valid.board.json"
WINDOW = 480  # максимум тиков показа (по 50 мс) за один вызов simulate()
LAST = 3599   # конец боя, 180 с


def alias(key):
    return key.split(":", 1)[-1].removeprefix("Capital ")


def resolve_cards(library):
    """{имя из рецепта: (ключ движка, максимальный уровень, это заклинание)}"""
    return {alias(key): (key, max(entry["levels"]), group == "spells")
            for group in ("units", "spells") for key, entry in library[group].items()}


def request_for(board_request, recipe, cards, quiet=False):
    board = board_request["board"]
    if recipe["district"] != board["id"]:
        raise ValueError(f"рецепт для {recipe['district']}, а база — {board['id']}")
    slug = layout.DISTRICTS[board["id"]][0]
    cells = layout.read_json(ROOT / f"district_topologies/{slug}_topology.json")["map"]["cells"]
    red = layout.red_zone(board["items"])
    orders, counts, last, outside = [], Counter(), 0, set()
    for order in recipe["orders"]:
        name, x, y, at = order["card"], order["x"], order["y"], order["at"]
        if name not in cards:
            raise ValueError(f"нет карты {name}; есть: {', '.join(sorted(cards))}")
        key, _, spell = cards[name]
        if not (0 <= cell(x) < 50 and 0 <= cell(y) < 50 and last <= at <= LAST):
            raise ValueError(f"{name}: клетка вне поля или нарушен порядок at")
        # Не запрет: зона расширяется по ходу боя, отказы сообщает движок.
        if not spell and (cells[cell(y)][cell(x)] != "deployment_zone" or (cell(x), cell(y)) in red):
            outside.add(f"{name} ({x},{y}) t{at}")
        last = at
        counts[name] += 1
        orders.append(dict(type=key, x=x, y=y, at=at))
    if outside and not quiet:
        print(f"вне стартовой зоны {len(outside)}: " + "; ".join(sorted(outside)[:3]))
    army = [dict(type=cards[n][0], level=cards[n][1], count=c) for n, c in counts.items()]
    return {**board_request, "army": army, "orders": orders}


def cell(value):
    """Клетка под точкой рецепта: целое число - центр клетки, .5 - граница."""
    return math.floor(value + 0.5)


def allow_fractions(native_trial):
    """Мост автора принимает только целые клетки, а команда движка - 1/512 клетки."""
    original = native_trial.compile_orders

    def compile_orders(request, library, database, size, margin, end):
        orders, carry = request["orders"], request.get("carry", [])
        whole = [[{**o, "x": cell(o["x"]), "y": cell(o["y"])} for o in rows] for rows in (orders, carry)]
        avatar, commands = original({**request, "orders": whole[0], "carry": whole[1]},
                                    library, database, size, margin, end)
        # перенесённые заклинания идут первыми командами
        sent = [*carry, *(o for o in orders if o["at"] <= end)]
        for order, command in zip(sent, commands, strict=True):
            command["c"].update({axis: round((order[axis] + margin + 0.5) * 512) for axis in ("x", "y")})
        return avatar, commands

    native_trial.compile_orders = compile_orders


def windows(orders):
    """Окна показа (from, until), вместе накрывающие все тики высадок: вне окна отказы не видны."""
    found = []
    for order in orders:
        if not found or order["at"] > found[-1][0] + WINDOW - 40:
            start = min(order["at"], LAST - 1)
            found.append((start, min(start + WINDOW, LAST + 1)))
    return found


def explain(board, order, frames):
    """Почему отклонена высадка: какие здания ещё стоят рядом к её тику и где ближайшая свободная точка."""
    hp = {}
    for frame in frames:
        if frame[0] > order["at"]:
            break
        hp.update(dict(frame[1]))
    standing = [item for i, item in enumerate(board["items"]) if hp.get(i, 1) > 0]
    here = (cell(order["x"]), cell(order["y"]))
    blockers = [f"{b['key']} ({b['x']},{b['y']})" for b in standing if here in layout.red_zone([b])]
    if not blockers:
        return "целых зданий рядом нет, причина другая"
    red = layout.red_zone(standing)
    slug = layout.DISTRICTS[board["id"]][0]
    cells = layout.read_json(ROOT / f"district_topologies/{slug}_topology.json")["map"]["cells"]
    points = []
    for x in range(50):
        for y in range(50):
            if (x, y) not in red and cells[y][x] in ("grass", "deployment_zone"):
                px = round(max(x - 0.5, min(x + 0.4, order["x"])), 1)
                py = round(max(y - 0.5, min(y + 0.4, order["y"])), 1)
                points.append(((px - order["x"]) ** 2 + (py - order["y"]) ** 2, px, py))
    _, px, py = min(points)
    return f"мешает {', '.join(blockers[:2])}; ближайшая свободная ({px},{py})"


def first_appearances(result):
    """{имя юнита: (тик, x, y)} — где движок впервые поставил каждый тип атакующих."""
    found = {}
    for frame in result["frames"]:
        for unit in frame[2]:
            name = alias(result["actors"].get(unit[1], str(unit[1])))
            if unit[7] == 0 and name not in found:
                found[name] = (frame[0], round(unit[2], 1), round(unit[3], 1))
    return found


def alive_at_end(view):
    """Живые атакующие в последнем кадре: отдельные тела (и призванные), не места в армии и не карты."""
    alive = Counter(alias(view["actors"].get(u[1], str(u[1])))
                    for u in view["frames"][-1][2] if u[7] == 0 and u[4] > 0)
    if not alive:
        return "0"
    return f"{alive.total()} ({', '.join(f'{name} {count}' for name, count in alive.most_common())})"


def deployment_observations(request, commands, library, end_tick):
    """Минимальные actor ticks для проверки появления войск после каждой команды."""
    deployments = []
    carried = len(request.get("carry", []))
    for i, order in enumerate(request["orders"]):
        if order.get("power"):
            continue
        key = order["type"]
        if key in library["spells"]:
            continue
        when = commands[carried + i]["c"]["base"]["t"]
        if when >= end_tick:
            continue
        members = library["units"].get(key, {}).get("members")
        actor = members[0]["actor"] if members else key
        deployments.append((i, when, actor))
    ticks = sorted({tick for _, when, _ in deployments for tick in (when, when + 1)})
    return deployments, ticks


def rejected_deployments(result, deployments, actors):
    """Повторяет критерий native_trial.simulate без визуализации полного боя."""
    if not deployments:
        return []
    by_tick = dict(result["actorFrames"])
    visuals = dict(result["actorVisualFrames"])
    rejected = []
    for index, tick, actor in deployments:
        before = {unit[0] for unit in by_tick[tick]}
        allied_after = {unit[0] for unit in visuals[tick + 1] if unit[1] == 0}
        appeared = any(unit[0] in allied_after and unit[0] not in before
                       and actors.get(unit[1]) == actor for unit in by_tick[tick + 1])
        if not appeared:
            rejected.append(index)
    return rejected


class NoPortraits:
    def composition_images(self, *args):
        return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recipes", nargs="*", type=Path)
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--seed", type=int, default=brute.SEED, help="сид боя")
    parser.add_argument("--brute", type=int, metavar="N", help="перебрать N вариантов таймингов и сидов одного рецепта")
    parser.add_argument("--jitter", type=float, default=1.0, help="разброс тайминга, ± секунд")
    parser.add_argument("--seeds", type=int, default=16, help="сколько сидов перебирать")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    args = parser.parse_args()
    if args.brute and len(args.recipes) != 1:
        parser.error("для --brute нужен ровно один рецепт")

    document = layout.read_json(args.base)
    problems = layout.validate(document)
    if problems:
        sys.exit(f"база невалидна, проблем {len(problems)}: " + "; ".join(problems[:3]))
    board_request = layout.engine_board(document)
    excess = layout.count_report(document)[0]
    if excess:  # движку это не мешает, в игре такую базу не построить
        print("ВНИМАНИЕ, сверх лимитов: " + ", ".join(f"{k} {u}/{m}" for k, (u, m) in excess.items()))
    slug = layout.DISTRICTS[board_request["board"]["id"]][0]
    paths = args.recipes or sorted((ROOT / "scenarios" / slug).glob("*.json"))
    if not paths:
        sys.exit(f"нет рецептов в scenarios/{slug}")

    engine = Path(os.environ["ENGINE"])
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(engine / "tools/village-viewer"), str(engine / "tools/clash-replay")]
    import serve
    from composition_library import local_catalogues

    allow_fractions(serve.native_trial)
    library = local_catalogues(NoPortraits())["capital"]
    cards = resolve_cards(library)
    catalogue = serve.village_editor.catalogue()[0]
    command = serve.linux_worker_command(archive=Path(os.environ["CLASH_TRIAL_RUNTIME"]),
                                         bundle=serve.PREPARED_BUNDLE)
    out_dir = ROOT / "data/interim/attacks"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"база {args.base.name}: объектов {len(board_request['board']['items'])}")

    with serve.ReplayPool(args.workers if args.brute else 1, worker_command=command) as pool:
        def simulate(request, start, end, seed=args.seed):
            return serve.native_trial.simulate(
                brute.Seeded(pool, seed), {**request, "from": start, "until": end}, catalogue,
                {"capital": library}, serve.DATABASE, serve.TEMPLATE)

        if args.brute:
            run_brute(args, serve, pool, simulate, board_request, layout.read_json(paths[0]), catalogue, library, cards)
            return

        for path in paths:
            recipe = layout.read_json(path)
            request = request_for(board_request, recipe, cards)
            # Отказы и появление юнитов движок отдаёт только для запрошенного окна.
            views = [simulate(request, a, b) for a, b in windows(request["orders"])]
            start = views[0]
            final = simulate(request, LAST - WINDOW, LAST)
            (out_dir / f"{recipe['name']}.json").write_text(
                json.dumps({"start": start, "final": final}), encoding="utf-8")
            refused = {i: view for view in views for i in view["rejected"]}
            rejected = [recipe["orders"][i]["card"] for i in sorted(refused)]
            score = final["score"]
            print(f"{recipe['name']}: отклонено {rejected or 0} | {score['stars']}* {score['percent']}% "
                  f"| живых в конце {alive_at_end(final)}")
            for i in sorted(refused):
                order = recipe["orders"][i]
                print(f"  #{i + 1} {order['at'] / 20:g}с {order['card']} ({order['x']},{order['y']}): "
                      + explain(board_request["board"], order, refused[i]["frames"]))
            print("  появились: " + ", ".join(
                f"{name} t{t} ({x},{y})" for name, (t, x, y) in first_appearances(start).items()))


def run_brute(args, serve, pool, simulate, board_request, recipe, catalogue, library, cards):
    native = serve.native_trial
    request_for(board_request, recipe, cards)  # проверка рецепта до долгого перебора
    actors = native.registry(serve.DATABASE)[2]

    def score(variant, seed):
        """Итог боя и отказы высадок из одного полного прогона движка."""
        request = request_for(board_request, variant, cards, quiet=True)
        level, _, size, margin = native.layout(request, catalogue, serve.DATABASE)
        avatar, commands = native.compile_orders(request, library, serve.DATABASE, size, margin, LAST)
        end = native.native_tick(LAST)
        deployments, actor_ticks = deployment_observations(request, commands, library, end)
        observations = (dict(actor_ticks=actor_ticks, actor_health=True, actor_visuals=True)
                        if actor_ticks else {})
        result = pool.run(dict(level=level, defender={}, attacker=avatar, globals=native.globals_for(serve.TEMPLATE),
                               calendar=dict(events=[]), timestamp=seed, end_tick=end, cmd=commands),
                          (end,), **observations)
        rejected = rejected_deployments(result, deployments, actors)
        left = sum(b["hp"] for b in result["frames"][-1]["buildings"])
        return result["stars"], result["destruction"], -len(rejected), -left

    found = brute.search(recipe, score, args.brute, round(args.jitter * 20), args.seeds, args.workers, random.Random(1))
    for place, ((stars, percent, _, negative_left), offsets, seed) in enumerate(found[:5], 1):
        variant = {**brute.shifted(recipe, offsets), "name": f"{recipe['name']}_top{place}"}
        request = request_for(board_request, variant, cards, quiet=True)
        refused = {i: view for a, b in windows(request["orders"])
                   for view in [simulate(request, a, b, seed)] for i in view["rejected"]}
        path = ROOT / f"data/interim/brute/{variant['name']}.json"
        brute.save(path, variant)
        print(f"\n{place}. {stars}* {percent}% | сид {seed} | отклонено {len(refused)} (проверка top-5) | {path.relative_to(ROOT)}")
        print("   " + brute.changes(recipe, offsets))
        for i in sorted(refused)[:4]:
            order = variant["orders"][i]
            print(f"   отказ {order['at'] / 20:g}с {order['card']}: "
                  + explain(board_request["board"], order, refused[i]["frames"]))


if __name__ == "__main__":
    main()
