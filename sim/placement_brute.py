"""Совместный поиск таймингов и координат с оценкой на фиксированной панели seed."""
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

SEED = 1284


def zero_genome(recipe):
    return tuple((0, 0.0, 0.0) for _ in recipe["orders"])


def apply(recipe, genome):
    """Применяет геном к исходному рецепту; индексы привязаны к исходному порядку."""
    orders = []
    for order, (dt, dx, dy) in zip(recipe["orders"], genome, strict=True):
        orders.append({
            **order,
            "at": max(0, min(3599, int(round(order["at"] + dt)))),
            "x": round(max(0.0, min(49.0, order["x"] + dx)), 3),
            "y": round(max(0.0, min(49.0, order["y"] + dy)), 3),
        })
    return {**recipe, "orders": sorted(orders, key=lambda item: item["at"])}


def mutate(rng, genome, time_jitter, placement_jitter, share):
    changed = []
    for dt, dx, dy in genome:
        if rng.random() < share:
            dt = rng.randint(-time_jitter, time_jitter)
        if rng.random() < share:
            dx += rng.uniform(-placement_jitter, placement_jitter)
        if rng.random() < share:
            dy += rng.uniform(-placement_jitter, placement_jitter)
        changed.append((dt, dx, dy))
    return tuple(changed)


def aggregate(scores):
    """Ранжирование по среднему результату панели, затем по худшим случаям."""
    if not scores:
        raise ValueError("пустая панель результатов")
    count = len(scores)
    stars = [score[0] for score in scores]
    destruction = [score[1] for score in scores]
    rejected = [-score[2] for score in scores]
    remaining = [-score[3] for score in scores]
    return (
        sum(stars) / count,
        sum(destruction) / count,
        -sum(rejected) / count,
        min(stars),
        -max(rejected),
        -sum(remaining) / count,
    )


def changes(recipe, genome):
    moved = []
    for i, (order, (dt, dx, dy)) in enumerate(zip(recipe["orders"], genome, strict=True), 1):
        if dt or dx or dy:
            moved.append((i, order["card"], dt, dx, dy))
    preview = ", ".join(
        f"#{i} {card}: t{dt / 20:+g}с, Δ({dx:+.2f},{dy:+.2f})"
        for i, card, dt, dx, dy in moved[:6]
    )
    return f"изменено действий {len(moved)}: {preview}" if moved else "исходные тайминги и координаты"


def search(recipe, score, tries, time_jitter, placement_jitter, seeds, workers, rng):
    """score(variant, seed) -> (stars, destruction, -rejected, -remaining_hp).

    Каждый кандидат оценивается на одной и той же панели SEED..SEED+seeds-1.
    """
    if tries < 1 or seeds < 1 or workers < 1:
        raise ValueError("tries, seeds и workers должны быть положительными")
    panel = tuple(SEED + i for i in range(seeds))
    zero = zero_genome(recipe)
    results = {}
    errors = 0
    started = time.time()
    print(f"панель оценки: seed {panel[0]}..{panel[-1]} ({len(panel)} боёв на вариант)")

    def evaluate_genomes(threads, genomes):
        nonlocal errors
        jobs = {
            threads.submit(score, apply(recipe, genome), seed): (genome, seed)
            for genome in genomes for seed in panel
        }
        collected = {genome: {} for genome in genomes}
        for job in as_completed(jobs):
            genome, seed = jobs[job]
            try:
                collected[genome][seed] = tuple(job.result())
            except Exception as error:
                errors += 1
                if errors > 20:
                    raise RuntimeError("слишком много сбоев движка") from error
        for genome, values in collected.items():
            if len(values) == len(panel):
                results[genome] = tuple(values[seed] for seed in panel)

    with ThreadPoolExecutor(workers) as threads:
        evaluate_genomes(threads, [zero])
        baseline = results.pop(zero)
        print("исходный рецепт: " + ", ".join(
            f"{seed}: {value[0]}* {value[1]}% ({-value[2]} отказов)"
            for seed, value in zip(panel, baseline, strict=True)
        ))
        results[zero] = baseline

        try:
            while len(results) < tries:
                best = sorted(results, key=lambda genome: aggregate(results[genome]), reverse=True)[:20]
                capacity = min(workers * 4, tries - len(results))
                batch = set()
                for _ in range(capacity * 8):
                    if len(batch) >= capacity:
                        break
                    if rng.random() < 0.5:
                        genome = mutate(rng, zero, time_jitter, placement_jitter, 1.0)
                    else:
                        genome = mutate(rng, rng.choice(best), time_jitter, placement_jitter, 0.15)
                    if genome not in results:
                        batch.add(genome)
                if not batch:
                    break
                evaluate_genomes(threads, sorted(batch))
                elapsed = max(time.time() - started, 1e-9)
                battles = sum(len(values) for values in results.values())
                rate = battles / elapsed
                top = max((aggregate(values) for values in results.values()))
                print(
                    f"\r{len(results)}/{tries} вариантов | {rate:.1f} боёв/с"
                    f" | лучшее среднее {top[0]:.2f}* {top[1]:.1f}%"
                    f" ({-top[2]:.2f} отказа)",
                    end="", flush=True
                )
        except KeyboardInterrupt:
            print("\nостановлено, показываю найденное")

    print(f"\nвариантов {len(results)}, боёв {sum(len(v) for v in results.values())}, сбоев {errors}")
    return [
        (aggregate(results[genome]), genome, tuple(zip(panel, results[genome], strict=True)))
        for genome in sorted(results, key=lambda item: aggregate(results[item]), reverse=True)
    ]
