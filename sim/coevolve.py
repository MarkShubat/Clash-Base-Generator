#!/usr/bin/env python3
"""Коэволюция базы и атаки на оригинальном движке (запускать через bash sim/coevolve.sh)."""
import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))
import coevo  # noqa: E402
import layout  # noqa: E402
import run_attack as attack  # noqa: E402


def save(path, document):
    """Атомарная запись: прерывание не портит чекпоинт."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temporary.replace(path)


def engine_battle(serve, pool, library, cards):
    """battle(document, recipe, seed) -> (звёзды, %, отклонённые номера, HP, разрушенное к высадкам)."""
    native = serve.native_trial
    catalogue = serve.village_editor.catalogue()[0]
    actors = native.registry(serve.DATABASE)[2]
    end = native.native_tick(attack.LAST)

    def battle(document, recipe, seed):
        request = attack.request_for(layout.engine_board(document), recipe, cards, quiet=True)
        level, _, size, margin = native.layout(request, catalogue, serve.DATABASE)
        avatar, commands = native.compile_orders(request, library, serve.DATABASE, size, margin, attack.LAST)
        deployments, ticks = attack.deployment_observations(request, commands, library, end)
        observations = dict(actor_ticks=ticks, actor_health=True, actor_visuals=True) if ticks else {}
        result = pool.run(dict(level=level, defender={}, attacker=avatar, globals=native.globals_for(serve.TEMPLATE),
                               calendar=dict(events=[]), timestamp=seed, end_tick=end, cmd=commands),
                          tuple(sorted({*ticks, end})), **observations)
        rejected = attack.rejected_deployments(result, deployments, actors)
        left = sum(building["hp"] for building in result["frames"][-1]["buildings"])
        frames = {frame["tick"]: frame["buildings"] for frame in result["frames"]}
        # id здания = 500000000 + номер объекта; ловушек в кадрах нет
        dead = {i: frozenset(b["id"] - 500_000_000 for b in frames[when] if not b["hp"]) if when in frames
                else frozenset() for i, when, _ in deployments}
        return result["stars"], result["destruction"], tuple(rejected), left, dead

    return battle


def engine_scorer(serve, pool, library, cards):
    battle = engine_battle(serve, pool, library, cards)

    def score(document, recipe, seed):
        stars, percent, rejected, left, _ = battle(document, recipe, seed)
        return stars, percent, -len(rejected), -left

    return score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipes", nargs="*", type=Path, help="начальные атаки (только для нового запуска)")
    parser.add_argument("--base", type=Path, help="начальная база (только для нового запуска)")
    parser.add_argument("--run", default="gq", help="имя запуска: data/interim/coevo/<имя>/")
    parser.add_argument("--generations", type=int, default=10, help="сколько поколений добавить")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    parser.add_argument("--check-seeds", type=int, default=8, help="размер отложенной панели в конце")
    # параметры ниже фиксируются при создании запуска
    for name, default, text in (
            ("seed", 1, "сид эволюции"), ("seeds", 4, "боёв на вариант"),
            ("attack-children", 24, "новых атак за поколение"), ("elite", 4, "сколько атак выживает"),
            ("base-children", 12, "новых баз за поколение"), ("hall", 4, "прошлых чемпионов в защите"),
            ("changes", 3, "до скольких объектов меняет мутация базы"), ("radius", 6, "сдвиг здания, клеток"),
            ("time-jitter", 20, "разброс тайминга, тиков"), ("placement-jitter", 2.0, "разброс высадки, клеток"),
            ("share", 0.15, "доля мутируемых высадок")):
        parser.add_argument(f"--{name}", type=type(default), default=default, help=f"{text} ({default})")
    args = parser.parse_args()
    if min(args.generations, args.workers, args.check_seeds, args.seeds, args.elite, args.changes) < 1:
        parser.error("счётчики должны быть положительными")

    folder = ROOT / "data/interim/coevo" / args.run
    path = folder / "state.json"
    if path.exists():
        if args.base or args.recipes:
            parser.error(f"запуск {args.run} уже есть: продолжение идёт без --base и рецептов, новый - другое --run")
        state = layout.read_json(path)
        print(f"продолжаю {args.run} с поколения {state['generation']}, параметры из чекпоинта")
    else:
        if not args.base or not args.recipes:
            parser.error("новому запуску нужны --base и хотя бы один рецепт")
        base = layout.read_json(args.base)
        problems = layout.validate(base)
        if problems:
            sys.exit("база невалидна: " + "; ".join(problems[:3]))
        config = {name: getattr(args, name) for name in (
            "seed", "seeds", "attack_children", "elite", "base_children", "hall", "changes", "radius",
            "time_jitter", "placement_jitter", "share")}
        state = coevo.new_state(base, [layout.read_json(p) for p in args.recipes], config)

    engine = Path(os.environ["ENGINE"])
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(engine / "tools/village-viewer"), str(engine / "tools/clash-replay")]
    import serve
    from composition_library import local_catalogues

    attack.allow_fractions(serve.native_trial)
    library = local_catalogues(attack.NoPortraits())["capital"]
    cards = attack.resolve_cards(library)
    spells = {name for name, (_, _, spell) in cards.items() if spell}
    for recipe in state["initial"]:  # ошибки в рецепте - до долгого счёта
        attack.request_for(layout.engine_board(state["reference"]), recipe, cards)
    command = serve.linux_worker_command(archive=Path(os.environ["CLASH_TRIAL_RUNTIME"]), bundle=serve.PREPARED_BUNDLE)

    with serve.ReplayPool(args.workers, worker_command=command) as pool:
        arena = coevo.Arena(engine_scorer(serve, pool, library, cards), state["reference"], spells, args.workers)
        started = time.time()
        try:
            for _ in range(args.generations):
                record = coevo.step(state, arena)
                save(path, state)
                save(folder / "best_base.json", state["base"])
                # в том виде, в каком атака считалась против этой базы (с переносом перекрытых высадок)
                save(folder / "best_attack.json", coevo.repair(
                    state["attacks"][0], layout.board_of(state["base"])[1],
                    layout.board_of(state["reference"])[1], spells))
                print(f"пок. {record['generation']}: лучшая атака {record['worst_stars']:.2f}* "
                      f"{record['worst_percent']:.1f}% (отказов {record['rejected']:.1f}) | база "
                      f"{'обновлена' if record['changed'] else 'прежняя'} | "
                      f"{arena.battles / max(time.time() - started, 1e-9):.1f} боёв/с")
        except KeyboardInterrupt:
            arena.threads.shutdown(cancel_futures=True)
            sys.exit(f"\nостановлено; сохранено поколение {layout.read_json(path)['generation'] if path.exists() else 0}")
        report = coevo.check(state, arena, args.check_seeds)
        save(folder / "check.json", report)
        print(f"отложенные seed ({args.check_seeds} шт., атак {report['attacks']}):")
        for name, label in (("reference", "исходная"), ("current", "текущая ")):
            r = report[name]
            print(f"  {label}: лучшая атака {r['worst_stars']:.2f}* {r['worst_percent']:.1f}% | "
                  f"средняя {r['mean_stars']:.2f}* {r['mean_percent']:.1f}%")
        print(f"боёв {arena.battles}, сбоев {arena.errors} | {folder.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
