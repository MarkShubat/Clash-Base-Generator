"""Совместный случайный поиск таймингов и координат в рецепте атаки."""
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
    """score(variant, seed) -> (stars, destruction, -rejected, -remaining_hp)."""
    evaluate = lambda variant, seed: tuple(score(variant, seed))
    zero = zero_genome(recipe)
    probes = [evaluate(recipe, SEED + i) for i in range(3)]
    print("контрольные сиды: " + ", ".join(
        f"{s}* {p}% ({-r} отказов)" for s, p, r, _ in probes
    ))
    results = {(zero, SEED): probes[0]}
    started, errors = time.time(), 0
    with ThreadPoolExecutor(workers) as threads:
        try:
            while len(results) + errors < tries:
                best = sorted(results, key=results.get, reverse=True)[:20]
                capacity = min(workers * 8, tries - len(results) - errors)
                batch = set()
                for _ in range(capacity * 4):
                    if len(batch) >= capacity:
                        break
                    if rng.random() < 0.5:
                        genome = mutate(rng, zero, time_jitter, placement_jitter, 1.0)
                        seed = SEED + rng.randrange(max(1, seeds))
                    else:
                        parent, seed = rng.choice(best)
                        genome = mutate(rng, parent, time_jitter, placement_jitter, 0.15)
                    key = (genome, seed)
                    if key not in results:
                        batch.add(key)
                if not batch:
                    break
                jobs = {
                    threads.submit(evaluate, apply(recipe, genome), seed): (genome, seed)
                    for genome, seed in sorted(batch, key=lambda item: (item[1], item[0]))
                }
                for job in as_completed(jobs):
                    try:
                        results[jobs[job]] = job.result()
                    except Exception as error:
                        errors += 1
                        if errors > 20:
                            raise RuntimeError("слишком много сбоев движка") from error
                elapsed = max(time.time() - started, 1e-9)
                rate = len(results) / elapsed
                top = max(results.values())
                print(
                    f"\r{len(results)}/{tries} | {rate:.1f} боёв/с"
                    f" | лучшее {top[0]}* {top[1]}% ({-top[2]} отказов)",
                    end="", flush=True
                )
        except KeyboardInterrupt:
            print("\nостановлено, показываю найденное")
    print(f"\nбоёв {len(results)}, сбоев {errors}")
    return [(results[key], *key) for key in sorted(results, key=results.get, reverse=True)]
