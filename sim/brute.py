"""Перебор таймингов (±jitter) и сидов боя. Вызывается из run_attack.py --brute."""
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

SEED = 1284  # timestamp, который мост автора ставит по умолчанию; из него движок берёт сид


class Seeded:
    """Пул, подменяющий сид в каждом бою."""

    def __init__(self, pool, seed):
        self.pool, self.seed = pool, seed

    @property
    def visual_samples(self):
        return self.pool.visual_samples

    def run(self, document, *args, **kwargs):
        return self.pool.run({**document, "timestamp": self.seed}, *args, **kwargs)


def fitness(stars, percent, rejected, left):
    """Сначала боевой результат, затем меньше отказов и оставшихся HP."""
    return stars, percent, -rejected, -left


def normalize_score(value):
    """Поддерживает старые score-функции (звёзды, %, -HP) и новый fitness."""
    if len(value) == 3:
        stars, percent, negative_left = value
        return stars, percent, 0, negative_left
    if len(value) == 4:
        return tuple(value)
    raise ValueError("score должен вернуть 3 или 4 компонента")


def shifted(recipe, offsets):
    """Рецепт со сдвинутыми тиками; offsets идут в порядке исходных высадок."""
    orders = [{**o, "at": max(0, min(3599, o["at"] + d))} for o, d in zip(recipe["orders"], offsets, strict=True)]
    return {**recipe, "orders": sorted(orders, key=lambda o: o["at"])}


def mutate(rng, offsets, jitter, share):
    return tuple(rng.randint(-jitter, jitter) if rng.random() < share else d for d in offsets)


def search(recipe, score, tries, jitter, seeds, workers, rng):
    """score возвращает новый 4-полевой fitness; старый формат из 3 полей тоже поддерживается."""
    evaluate = lambda variant, seed: normalize_score(score(variant, seed))
    zero = (0,) * len(recipe["orders"])
    raw_probe = [score(recipe, SEED + i) for i in range(3)]
    tracks_rejections = len(raw_probe[0]) == 4
    probe = [normalize_score(value) for value in raw_probe]
    if tracks_rejections:
        probe_text = ", ".join(f"{s}* {p}% ({-r} отказов)" for s, p, r, _ in probe)
    else:
        probe_text = ", ".join(f"{value[0]}* {value[1]}%" for value in probe)
    print(f"как есть, сиды {SEED}..{SEED + 2}: " + probe_text)
    if len(set(probe)) == 1:
        print("сид на итог не повлиял: перебираю только тайминги")
        seeds = 1
    results = {(zero, SEED): probe[0]}
    started, errors = time.time(), 0
    with ThreadPoolExecutor(workers) as threads:
        try:
            while len(results) + errors < tries:
                best = sorted(results, key=results.get, reverse=True)[:20]
                batch = set()
                for _ in range(min(workers * 8, tries - len(results) - errors) * 3):
                    if len(batch) >= min(workers * 8, tries - len(results) - errors):
                        break
                    # половина попыток с нуля, половина - правки лучших найденных
                    if rng.random() < 0.5:
                        key = (mutate(rng, zero, jitter, 1), SEED + rng.randrange(seeds))
                    else:
                        offsets, seed = rng.choice(best)
                        key = (mutate(rng, offsets, jitter, 0.15), seed)
                    if key not in results:
                        batch.add(key)
                if not batch:
                    break
                jobs = {threads.submit(evaluate, shifted(recipe, k[0]), k[1]): k for k in sorted(batch)}
                for job in as_completed(jobs):
                    try:
                        results[jobs[job]] = job.result()
                    except Exception as error:  # один сбой не должен терять весь перебор
                        errors += 1
                        if errors > 20:
                            raise RuntimeError("слишком много сбоев движка") from error
                rate = len(results) / (time.time() - started)
                top = max(results.values())
                print(f"\r{len(results)}/{tries} | {rate:.1f} боёв/с | осталось ~{(tries - len(results)) / rate / 60:.0f} мин"
                      f" | лучшее {top[0]}* {top[1]}% ({-top[2]} отказов)", end="", flush=True)
        except KeyboardInterrupt:
            print("\nостановлено, показываю найденное")
    print(f"\nбоёв {len(results)}, сбоев {errors}")
    return [(results[k], *k) for k in sorted(results, key=results.get, reverse=True)]


def changes(recipe, offsets):
    moved = sorted(((abs(d), i, d) for i, d in enumerate(offsets) if d), reverse=True)
    text = ", ".join(f"#{i + 1} {recipe['orders'][i]['card']} {d / 20:+g}с" for _, i, d in moved[:6])
    return f"сдвинуто {len(moved)}: {text}" if moved else "тайминги исходные"


def save(path, recipe):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(recipe, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
