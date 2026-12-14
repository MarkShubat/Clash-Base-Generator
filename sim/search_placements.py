#!/usr/bin/env python3
"""Совместный поиск таймингов и координат высадки на оригинальном движке."""
import argparse
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))
import brute
import layout
import placement_brute
import run_attack as attack

LAST = attack.LAST


class NoPortraits:
    def composition_images(self, *args):
        return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--tries", type=int, default=1000)
    parser.add_argument("--jitter", type=float, default=1.0, help="разброс тайминга, ± секунд")
    parser.add_argument("--placement-jitter", type=float, default=2.0, help="разброс координат, ± клеток")
    parser.add_argument("--seeds", type=int, default=16)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    args = parser.parse_args()
    if args.tries < 1 or args.seeds < 1 or args.workers < 1:
        parser.error("--tries, --seeds и --workers должны быть положительными")

    board_document = layout.read_json(args.base)
    problems = layout.validate(board_document)
    if problems:
        sys.exit("база невалидна: " + "; ".join(problems[:3]))
    board_request = layout.engine_board(board_document)
    recipe = layout.read_json(args.recipe)
    print(f"база {args.base.name}: объектов {len(board_request['board']['items'])}")

    engine = Path(os.environ["ENGINE"])
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(engine / "tools/village-viewer"), str(engine / "tools/clash-replay")]
    import serve
    from composition_library import local_catalogues

    attack.allow_fractions(serve.native_trial)
    library = local_catalogues(NoPortraits())["capital"]
    cards = attack.resolve_cards(library)
    catalogue = serve.village_editor.catalogue()[0]
    command = serve.linux_worker_command(
        archive=Path(os.environ["CLASH_TRIAL_RUNTIME"]), bundle=serve.PREPARED_BUNDLE
    )
    native = serve.native_trial
    attack.request_for(board_request, recipe, cards)
    actors = native.registry(serve.DATABASE)[2]
    end = native.native_tick(LAST)
    out_dir = ROOT / "data/interim/placement-brute"
    out_dir.mkdir(parents=True, exist_ok=True)

    with serve.ReplayPool(args.workers, worker_command=command) as pool:
        def score(variant, seed):
            request = attack.request_for(board_request, variant, cards, quiet=True)
            level, _, size, margin = native.layout(request, catalogue, serve.DATABASE)
            avatar, commands = native.compile_orders(request, library, serve.DATABASE, size, margin, LAST)
            deployments, actor_ticks = attack.deployment_observations(request, commands, library, end)
            observations = (
                dict(actor_ticks=actor_ticks, actor_health=True, actor_visuals=True)
                if actor_ticks else {}
            )
            result = pool.run(
                dict(level=level, defender={}, attacker=avatar,
                     globals=native.globals_for(serve.TEMPLATE), calendar=dict(events=[]),
                     timestamp=seed, end_tick=end, cmd=commands),
                (end,), **observations
            )
            rejected = attack.rejected_deployments(result, deployments, actors)
            left = sum(building["hp"] for building in result["frames"][-1]["buildings"])
            return result["stars"], result["destruction"], -len(rejected), -left

        found = placement_brute.search(
            recipe, score, args.tries, round(args.jitter * 20),
            args.placement_jitter, args.seeds, args.workers, random.Random(1)
        )
        for rank, (fitness, genome, seed_scores) in enumerate(found[:5], 1):
            mean_stars, mean_percent, mean_negative_rejected, worst_stars, _, _ = fitness
            diagnostic_seed, _ = seed_scores[0]
            variant = placement_brute.apply(recipe, genome)
            variant["name"] = f"{recipe['name']}_placement_top{rank}"
            output = out_dir / f"{variant['name']}.json"
            output.write_text(json.dumps(variant, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            request = attack.request_for(board_request, variant, cards, quiet=True)
            refused = {
                index: view
                for start, finish in attack.windows(request["orders"])
                for view in [serve.native_trial.simulate(
                    brute.Seeded(pool, diagnostic_seed), {**request, "from": start, "until": finish},
                    catalogue, {"capital": library}, serve.DATABASE, serve.TEMPLATE
                )]
                for index in view["rejected"]
            }
            print(
                f"\n{rank}. среднее {mean_stars:.2f}* / {mean_percent:.1f}%"
                f" | среднее отказов {-mean_negative_rejected:.2f}"
                f" | худший бой {worst_stars}* | {output.relative_to(ROOT)}"
            )
            print("   по seed: " + ", ".join(
                f"{seed}: {value[0]}* {value[1]}% ({-value[2]} отказов)"
                for seed, value in seed_scores
            ))
            print("   " + placement_brute.changes(recipe, genome))
            for index in sorted(refused)[:4]:
                order = variant["orders"][index]
                print(
                    f"   отказ {order['at'] / 20:g}с {order['card']} "
                    f"({order['x']},{order['y']}): "
                    + attack.explain(board_request["board"], order, refused[index]["frames"])
                )


if __name__ == "__main__":
    main()
