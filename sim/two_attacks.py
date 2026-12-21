#!/usr/bin/env python3
"""Две атаки на район подряд с переносом состояния (запускать через bash sim/two_attacks.sh).

Без второго рецепта второй атакой идёт копия первого. --tries N мутирует только вторую атаку,
пока она не сносит всё на всех seed. Первая по умолчанию начинается с seed эталонной проверки.
"""
import argparse
import json
import math
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))
import army  # noqa: E402
import coevo  # noqa: E402
import coevolve  # noqa: E402
import layout  # noqa: E402
import run_attack as attack  # noqa: E402

SEED = 300_000  # первый seed независимой проверки эталона
TOLERANCE = 0.02  # движок хранит сотые доли HP


def carried_spells(recipe, cards, library):
    """Заклинания, действующие и в следующей атаке (carryOver() в native-trial.js автора)."""
    carry = []
    for order in recipe["orders"]:
        key, level, spell = cards[order["card"]]
        waves = library["spells"][key]["stats"][level].get("waves", 0) if spell else 0
        if waves > 0 and order["at"] < attack.LAST:
            carry.append(dict(type=key, x=order["x"], y=order["y"], waves=waves, level=level))
    return carry


def district_remaining(palette, items, hp, spent, before=None):
    """request["remaining"] для следующей атаки. hp - {номер здания: HP в конце}, нет в кадре - разрушено."""
    remaining = []
    for i, item in enumerate(items):
        if palette[item["key"]]["group"] == "trap":
            remaining.append(0 if i in spent or (before is not None and not before[i]) else 1)
        else:
            remaining.append(hp.get(i, 0))
    return remaining


def district_score(palette, items, remaining):
    """(звёзды, %) по всему району - та же формула, что в native_trial.simulate после первой атаки."""
    groups = [palette[item["key"]]["group"] for item in items]
    scored = [i for i, group in enumerate(groups) if group not in ("trap", "wall")]
    down = sum(not remaining[i] for i in scored)
    percent = 100 if down == len(scored) else min(99, math.ceil(100 * down / len(scored)))
    stars = int(not remaining[groups.index("hall")]) + int(percent >= 50) + int(percent == 100)
    return stars, percent


def survivor_hp(result, tick):
    """Все живые атакующие, включая призванных. В native HP в сотых."""
    sides = {row[0]: row[1] for row in dict(result["actorVisualFrames"])[tick]}
    return sum(row[4] for row in dict(result["actorFrames"])[tick]
               if row[4] > 0 and sides[row[0]] == 0) / 100


def deployment_history(items, palette, frames, before, checkpoints):
    """Visible destruction immediately before troop commands, encoded as bit sets."""
    visible = {i for i, item in enumerate(items)
               if palette[item["key"]]["group"] != "trap" and not palette[item["key"]].get("hidden")}
    initial = sum(1 << i for i in visible if before is not None and before[i] <= 0)
    alive = [i for i in visible if frames[0].get(i, 0) > 0]
    history = {0: initial}
    for at, tick in checkpoints.items():
        if tick in frames:
            history[at] = initial | sum(1 << i for i in alive if frames[tick].get(i, 0) <= 0)
    return history


def district_battle(serve, pool, library, cards, *, survivors=False, trace=False):
    """battle(document, recipe, seed, state=None) -> итог атаки и состояние района после неё."""
    native = serve.native_trial
    catalogue = serve.village_editor.catalogue()[0]
    palette = catalogue["modes"]["capital"]
    actors = native.registry(serve.DATABASE)[2]
    end = native.native_tick(attack.LAST)

    def battle(document, recipe, seed, state=None):
        request = attack.request_for(layout.engine_board(document), recipe, cards, quiet=True)
        if state:
            request.update(remaining=state["remaining"], carry=state["carry"])
        items = request["board"]["items"]
        level, placed, size, margin = native.layout(request, catalogue, serve.DATABASE)
        avatar, commands = native.compile_orders(request, library, serve.DATABASE, size, margin, attack.LAST)
        replay = dict(level=level, defender={}, attacker=avatar, globals=native.globals_for(serve.TEMPLATE),
                      calendar=dict(events=[]), timestamp=seed, end_tick=end, cmd=commands)
        native.resume_district(replay, request, placed, catalogue)  # убирает разрушенное из placed и базы
        deployments, ticks = attack.deployment_observations(request, commands, library, end)
        if survivors:
            ticks = sorted({*ticks, end})
        observations = dict(actor_ticks=ticks, actor_health=True, actor_visuals=True) if ticks else {}
        # Only building snapshots. Do not request additional actor observations.
        checkpoints = {}
        if trace:
            checkpoints = {recipe["orders"][i]["at"]: when - 1 for i, when, _ in deployments
                           if when > 1 and recipe["orders"][i]["at"] > 0}
        samples = tuple(sorted({0, *ticks, *checkpoints.values(), end}))
        result = pool.run(replay, samples, defenses=True, **observations)
        frames = {frame["tick"]: {placed[b["id"]][0]: b["hp"] for b in frame["buildings"] if b["id"] in placed}
                  for frame in result["frames"]}
        unrestored = []
        if state:  # на тике 0 HP обязаны совпасть с переданными
            unrestored = [i for i, _, _ in placed.values()
                          if abs(frames[0].get(i, 0) - state["remaining"][i]) > TOLERANCE]
        spent = {row[0] - 503_000_000 for _, rows in result["defenseFrames"] for row in rows if row[2]}
        remaining = district_remaining(palette, items, frames[end], spent, state and state["remaining"])
        stars, percent = district_score(palette, items, remaining)
        if not state:
            stars, percent = result["stars"], result["destruction"]
        return dict(
            stars=stars, percent=percent,
            **({"zones": deployment_history(items, palette, frames, state and state["remaining"], checkpoints),
                "observed": tuple(i for i, _, _ in deployments if recipe["orders"][i].get("late"))}
               if trace else {}),
            **({"survivor_hp": survivor_hp(result, end)} if survivors else {}),
            formula=district_score(palette, items, remaining),
            rejected=attack.rejected_deployments(result, deployments, actors),
            remaining=remaining, unrestored=unrestored,
            building_hp=sum(h for h, item in zip(remaining, items)
                            if palette[item["key"]]["group"] not in ("trap", "wall")),
            hp_left=sum(hp for i, hp in enumerate(remaining) if palette[items[i]["key"]]["group"] != "trap"),
        )

    return battle


def two_attacks(battle, document, first, second, seed, carry, state=None):
    """(итог первой, итог второй). Если первая снесла всё, вторая не нужна: (a, a)."""
    a = state or battle(document, first, seed)
    if a["percent"] == 100:
        return a, {**a, "rejected": [], "unrestored": []}
    return a, battle(document, second, seed, {"remaining": a["remaining"], "carry": carry})


def problems(a, b):
    """Нарушения переноса состояния между атаками."""
    found = []
    if b["unrestored"]:
        found.append(f"HP не восстановлены у {len(b['unrestored'])} объектов")
    if any(after > before + TOLERANCE for before, after in zip(a["remaining"], b["remaining"], strict=True)):
        found.append("разрушенное или повреждённое восстановилось")
    if b["formula"][1] < a["formula"][1]:
        found.append("общий процент убыл")
    return found


def rank(results):
    """Сила второй атаки на панели: звёзды, %, меньше отказов, меньше HP."""
    count = len(results)
    return (sum(r["stars"] for r in results) / count, sum(r["percent"] for r in results) / count,
            -sum(len(r["rejected"]) for r in results) / count, -sum(r["hp_left"] for r in results) / count)


def done(results):
    return all(r["percent"] == 100 and not r["rejected"] for r in results)


def improve(battle, document, second, firsts, seeds, carry, results, tries, workers, rng):
    """Случайные мутации лучшей второй атаки; не больше tries вариантов."""
    best, tried = (rank(results), second, results), 0
    with ThreadPoolExecutor(workers) as threads:
        while tried < tries and not done(best[2]):
            batch = [coevo.mutate_attack(rng, best[1], 20, 2.0, 0.15) for _ in range(min(workers, tries - tried))]
            jobs = [[threads.submit(two_attacks, battle, document, None, recipe, seed, carry, a)
                     for a, seed in zip(firsts, seeds)] for recipe in batch]
            for recipe, row in zip(batch, jobs):
                found = [job.result()[1] for job in row]
                if rank(found) > best[0]:
                    best = rank(found), recipe, found
            tried += len(batch)
            print(f"\r{tried}/{tries} | лучшая вторая: {best[0][0]:.2f}* {best[0][1]:.1f}%", end="", flush=True)
    if tried:
        print()
    return best[1], best[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("first", type=Path, help="рецепт первой атаки")
    parser.add_argument("second", type=Path, nargs="?", help="рецепт второй (по умолчанию - копия первого)")
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=8)
    parser.add_argument("--seed-from", type=int, default=SEED)
    parser.add_argument("--tries", type=int, default=0, help="вариантов второй атаки (0 - не искать)")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    parser.add_argument("--run", default="gq", help="папка результата в data/interim/two_attacks/")
    args = parser.parse_args()
    if args.seeds < 1 or args.workers < 1 or args.tries < 0:
        parser.error("счётчики должны быть положительными")

    base = layout.read_json(args.base)
    errors = layout.validate(base)
    if errors:
        sys.exit("база невалидна: " + "; ".join(errors[:3]))
    first = layout.read_json(args.first)
    second = layout.read_json(args.second or args.first)
    if not args.second:
        second = {**second, "name": f"{second['name']}_second"}

    engine = Path(os.environ["ENGINE"])
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(engine / "tools/village-viewer"), str(engine / "tools/clash-replay")]
    import serve
    from composition_library import local_catalogues

    attack.allow_fractions(serve.native_trial)
    library = local_catalogues(attack.NoPortraits())["capital"]
    cards = attack.resolve_cards(library)
    for recipe in (first, second):  # ошибки в рецепте - до боя
        attack.request_for(layout.engine_board(base), recipe, cards, quiet=True)
    limits = army.load()
    for recipe in (first, second):  # лимиты армии и правило переноса - предупреждения, бой не блокируют
        print(army.summary(recipe, limits))
    for line in army.carry_mismatch(library, cards, limits):
        print(f"ВНИМАНИЕ, перенос заклинаний: {line}")
    carry = carried_spells(first, cards, library)
    seeds = [args.seed_from + i for i in range(args.seeds)]
    command = serve.linux_worker_command(archive=Path(os.environ["CLASH_TRIAL_RUNTIME"]), bundle=serve.PREPARED_BUNDLE)
    print(f"1-я {first['name']}, 2-я {second['name']} | переносится заклинаний: {len(carry)}")

    with serve.ReplayPool(args.workers, worker_command=command) as pool:
        battle = district_battle(serve, pool, library, cards)
        with ThreadPoolExecutor(args.workers) as threads:
            pairs = list(threads.map(lambda s: two_attacks(battle, base, first, second, s, carry), seeds))
        firsts, results = [a for a, _ in pairs], [b for _, b in pairs]
        if args.tries:
            second, results = improve(battle, base, second, firsts, seeds, carry, results,
                                      args.tries, args.workers, random.Random(1))
        repeat = two_attacks(battle, base, first, second, seeds[0], carry)

    for seed, a, b in zip(seeds, firsts, results, strict=True):
        print(f"seed {seed}: 1-я {a['stars']}* {a['percent']}% (отказов {len(a['rejected'])}) | "
              f"после 2-й {b['stars']}* {b['percent']}% (отказов {len(b['rejected'])})")
    for label, row in (("после 1-й", firsts), ("после 2-х", results)):
        print(f"{label}: {sum(r['stars'] for r in row) / len(row):.2f}* "
              f"{sum(r['percent'] for r in row) / len(row):.1f}% | 100% на {sum(r['percent'] == 100 for r in row)} "
              f"из {len(row)}")

    found = sorted({text for a, b in zip(firsts, results) for text in problems(a, b)})
    if repeat != (firsts[0], results[0]):
        found.append("повтор на том же seed дал другой итог")
    formula = sum((a["stars"], a["percent"]) == a["formula"] for a in firsts)
    print(f"перенос: {'OK' if not found else 'ОШИБКА: ' + '; '.join(found)} | "
          f"формула % совпала с движком на {formula} из {len(firsts)} первых атак")

    folder = ROOT / "data/interim/two_attacks" / args.run
    coevolve.save(folder / "second.json", second)
    coevolve.save(folder / "state.json", {"seed": seeds[0], "remaining": firsts[0]["remaining"], "carry": carry})
    coevolve.save(folder / "report.json", {str(s): {"first": a, "second": b}
                                           for s, a, b in zip(seeds, firsts, results)})
    print(f"сохранено: {folder.relative_to(ROOT)}/")
    if found:
        sys.exit(1)


if __name__ == "__main__":
    main()
