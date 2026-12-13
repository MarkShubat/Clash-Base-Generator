#!/usr/bin/env python3
"""Одна проверочная атака по нашей базе в движке (запускать через bash sim/run_layout.sh).

Без --troops только загружает базу; с --troops N высаживает N юнитов в ближайшую клетку зоны высадки.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import layout  # noqa: E402

WINDOW = 480  # максимум тиков показа (по 50 мс) за один вызов simulate()


def deploy_cell(board):
    slug = layout.DISTRICTS[board["id"]][0]
    cells = layout.read_json(ROOT / f"district_topologies/{slug}_topology.json")["map"]["cells"]
    zone = [(x, y) for y, row in enumerate(cells) for x, cell in enumerate(row) if cell == "deployment_zone"]
    return min(zone, key=lambda c: min(abs(c[0] - i["x"]) + abs(c[1] - i["y"]) for i in board["items"]))


def request_for(board_request, card, level, count, seconds):
    until = seconds * 20 - 1
    orders = []
    if count:
        x, y = deploy_cell(board_request["board"])
        orders = [dict(type=card, x=x, y=y, at=i) for i in range(count)]
    return {**board_request, "from": max(0, until - WINDOW), "until": until,
            "army": [dict(type=card, level=level, count=count)], "orders": orders}


class NoPortraits:
    def composition_images(self, *args):
        return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("layout", type=Path)
    parser.add_argument("--troops", type=int, default=0)
    parser.add_argument("--card", default="capital:Super Barbarian")
    parser.add_argument("--level", type=int, help="уровень юнита; по умолчанию максимальный")
    parser.add_argument("--seconds", type=int, default=180, choices=range(2, 181), metavar="2..180")
    args = parser.parse_args()

    document = layout.read_json(args.layout)
    problems = layout.validate(document)
    if problems:
        sys.exit(f"база невалидна, проблем {len(problems)}: " + "; ".join(problems[:3]))

    engine = Path(os.environ["ENGINE"])
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(engine / "tools/village-viewer"), str(engine / "tools/clash-replay")]
    import serve
    from composition_library import local_catalogues

    library = local_catalogues(NoPortraits())
    cards = library["capital"]["units"]
    if args.card not in cards:
        sys.exit("нет такой карты; есть: " + ", ".join(sorted(cards)))
    request = request_for(layout.engine_board(document), args.card,
                          args.level or max(cards[args.card]["levels"]), args.troops, args.seconds)

    command = serve.linux_worker_command(archive=Path(os.environ["CLASH_TRIAL_RUNTIME"]),
                                         bundle=serve.PREPARED_BUNDLE)
    with serve.ReplayPool(1, worker_command=command) as pool:
        result = serve.native_trial.simulate(pool, request, serve.village_editor.catalogue()[0],
                                             library, serve.DATABASE, serve.TEMPLATE)
    out = ROOT / "data/interim/run_layout.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result), encoding="utf-8")
    print(f"загружено объектов: {len(request['board']['items'])} | высадок: {args.troops}, "
          f"отклонено: {len(result['rejected'])} | {result['score']['stars']}* {result['score']['percent']}% "
          f"| {args.seconds} с")


if __name__ == "__main__":
    main()
