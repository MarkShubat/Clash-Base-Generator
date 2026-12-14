#!/usr/bin/env python3
"""Атаки по нашей базе в движке (запускать через bash sim/run_attack.sh).

Без аргументов прогоняет все рецепты района на образцовой базе.
"""
import argparse
import json
import math
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import layout  # noqa: E402

BASE = ROOT / "examples/golem_quarry/valid.board.json"
WINDOW = 480  # максимум тиков показа (по 50 мс) за один вызов simulate()
LAST = 3599   # конец боя, 180 с


def alias(key):
    return key.split(":", 1)[-1].removeprefix("Capital ")


def resolve_cards(library):
    """{имя из рецепта: (ключ движка, максимальный уровень, это заклинание)}"""
    return {alias(key): (key, max(entry["levels"]), group == "spells")
            for group in ("units", "spells") for key, entry in library[group].items()}


def request_for(board_request, recipe, cards):
    board = board_request["board"]
    if recipe["district"] != board["id"]:
        raise ValueError(f"рецепт для {recipe['district']}, а база — {board['id']}")
    slug = layout.DISTRICTS[board["id"]][0]
    cells = layout.read_json(ROOT / f"district_topologies/{slug}_topology.json")["map"]["cells"]
    red = layout.red_zone(board["items"])
    orders, counts, last = [], Counter(), 0
    for order in recipe["orders"]:
        name, x, y, at = order["card"], order["x"], order["y"], order["at"]
        if name not in cards:
            raise ValueError(f"нет карты {name}; есть: {', '.join(sorted(cards))}")
        key, _, spell = cards[name]
        if not (0 <= cell(x) < 50 and 0 <= cell(y) < 50 and last <= at <= LAST):
            raise ValueError(f"{name}: клетка вне поля или нарушен порядок at")
        if not spell and cells[cell(y)][cell(x)] != "deployment_zone":
            raise ValueError(f"{name}: клетка ({x},{y}) не в зоне высадки")
        # Позже первого тика здания могли быть разрушены: тогда решает движок (rejected).
        if not spell and (cell(x), cell(y)) in red and at == recipe["orders"][0]["at"]:
            raise ValueError(f"{name}: клетка ({x},{y}) в запретной зоне у здания")
        last = at
        counts[name] += 1
        orders.append(dict(type=key, x=x, y=y, at=at))
    army = [dict(type=cards[n][0], level=cards[n][1], count=c) for n, c in counts.items()]
    return {**board_request, "army": army, "orders": orders}


def cell(value):
    """Клетка под точкой рецепта: целое число - центр клетки, .5 - граница."""
    return math.floor(value + 0.5)


def allow_fractions(native_trial):
    """Мост автора принимает только целые клетки, а команда движка - 1/512 клетки."""
    original = native_trial.compile_orders

    def compile_orders(request, library, database, size, margin, end):
        orders = request["orders"]
        whole = [{**o, "x": cell(o["x"]), "y": cell(o["y"])} for o in orders]
        avatar, commands = original({**request, "orders": whole}, library, database, size, margin, end)
        sent = [o for o in orders if o["at"] <= end]
        for order, command in zip(sent, commands[len(request.get("carry", [])):], strict=True):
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


def first_appearances(result):
    """{имя юнита: (тик, x, y)} — где движок впервые поставил каждый тип атакующих."""
    found = {}
    for frame in result["frames"]:
        for unit in frame[2]:
            name = alias(result["actors"].get(unit[1], str(unit[1])))
            if unit[7] == 0 and name not in found:
                found[name] = (frame[0], round(unit[2], 1), round(unit[3], 1))
    return found


class NoPortraits:
    def composition_images(self, *args):
        return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recipes", nargs="*", type=Path)
    parser.add_argument("--base", type=Path, default=BASE)
    args = parser.parse_args()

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

    with serve.ReplayPool(1, worker_command=command) as pool:
        def simulate(request, start, end):
            return serve.native_trial.simulate(
                pool, {**request, "from": start, "until": end}, catalogue,
                {"capital": library}, serve.DATABASE, serve.TEMPLATE)

        for path in paths:
            recipe = layout.read_json(path)
            request = request_for(board_request, recipe, cards)
            # Отказы и появление юнитов движок отдаёт только для запрошенного окна.
            views = [simulate(request, a, b) for a, b in windows(request["orders"])]
            start = views[0]
            final = simulate(request, LAST - WINDOW, LAST)
            (out_dir / f"{recipe['name']}.json").write_text(
                json.dumps({"start": start, "final": final}), encoding="utf-8")
            rejected = [recipe["orders"][i]["card"] for i in sorted({i for view in views for i in view["rejected"]})]
            alive = sum(1 for u in final["frames"][-1][2] if u[7] == 0 and u[4] > 0)
            score = final["score"]
            print(f"{recipe['name']}: отклонено {rejected or 0} | {score['stars']}* {score['percent']}% "
                  f"| живых в конце {alive}")
            print("  появились: " + ", ".join(
                f"{name} t{t} ({x},{y})" for name, (t, x, y) in first_appearances(start).items()))


if __name__ == "__main__":
    main()
