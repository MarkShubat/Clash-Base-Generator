"""Replay a single E2 wave on Skeleton Park. No trainer or checkpoint access."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "sim"), str(ROOT / "tools")]
import army
import layout


def parse(doc):
    base = doc["layout"]
    district = base["board"]["id"]
    if district != "SkeletonParkDistrict":
        raise ValueError("Нужен Парк скелетов")
    waves = doc["trace"]
    if len(waves) != 1 or not waves[0]["commands"]:
        raise ValueError("Нужна одна непустая атака")
    orders = []
    for i, (tick, card, x, y) in enumerate(waves[0]["commands"], 1):
        if (type(tick) is not int or not 0 <= tick < 3600
                or orders and tick <= orders[-1]["at"]
                or not isinstance(card, str)
                or any(type(v) not in (float, int) or not -.5 <= v < 49.5 for v in (x, y))):
            raise ValueError(f"Команда {i}: проверь тик, порядок и координаты")
        orders.append(dict(at=tick, card=card, x=x, y=y))
    recipe = dict(name="S0", district=district, orders=orders)
    errors = army.problems(recipe, army.load())
    if errors:
        raise ValueError(", ".join(errors))
    return base, recipe


def run(engine, base, recipe, seed):
    from rl.engine import Drop
    rejected = []
    with engine.session(base, recipe, seed) as b:
        b.worker.delta = True
        for i, order in enumerate(recipe["orders"], 1):
            tick = engine.serve.native_trial.native_tick(order["at"])
            if tick >= b.end or b.done:
                break
            if tick > b.tick:
                b.step(tick, borrow=True)
            if b.done:
                break
            if b.tick != tick:
                raise ValueError(f"Конфликт времени команды {i}")
            if b.try_drop(Drop(order["card"], order["x"], order["y"])) is None:
                rejected.append(dict(index=i, native_tick=tick, **order))
        if not b.done:
            b.step(b.end, borrow=True)
        result = b.result()
        return dict(seed=seed, stars=result["stars"], percent=result["percent"],
                    end_tick=result["tick"], rejected=rejected,
                    skipped=len(recipe["orders"]) - len(b.sent) - len(rejected))


def clean(row):
    return (row["stars"] == 3 and row["percent"] == 100
            and not row["rejected"] and not row["skipped"])


def benchmark(play, seed, start, count, out):
    def record(stage, row):
        print(json.dumps(dict(stage=stage, **row)), file=out, flush=True)

    first = play(seed)
    record("reference", first)
    print(first)
    if not clean(first):
        raise ValueError("Сначала доведи эталон до 100% без отказов и пропусков")
    for _ in range(2):
        repeat = play(seed)
        record("reference", repeat)
        if repeat != first:
            raise ValueError("Результат эталона расходится")
    wins = strict = refused = 0
    total = 0
    for k in range(start, start + count):
        row = play(k)
        record("baseline", row)
        total += row["percent"]
        wins += row["stars"] == 3 and row["percent"] == 100
        strict += clean(row)
        refused += bool(row["rejected"])
    if count:
        print(f"Ваншоты {wins}/{count}, без отказов и пропусков {strict}, "
              f"боёв с отказами {refused}, среднее {total/count:.2f}%")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("replay", type=Path)
    p.add_argument("--seed", type=int)
    p.add_argument("--start", type=int, default=400000)
    p.add_argument("--count", type=int, default=0)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    raw = a.replay.read_bytes()
    base, recipe = parse(json.loads(raw))
    errors = layout.validate(base)
    if errors:
        raise ValueError("\n".join(errors))
    print(army.summary(recipe, army.load()))
    if a.seed is None and not a.count and not a.out:
        return
    if (a.seed is None or not a.out or a.count < 0 or a.start < 0
            or a.start <= a.seed < a.start + a.count):
        p.error("Укажи --out и --seed вне диапазона серии, --count и --start >= 0")
    repo = Path(os.environ["ENGINE"])
    sys.path.extend(str(repo / "tools" / name) for name in ("village-viewer", "clash-replay"))
    import two_attacks as t
    import serve
    from linux_runtime import local_worker_command
    from composition_library import local_catalogues
    from rl.engine import CapitalEngine
    library = local_catalogues(t.attack.NoPortraits())["capital"]
    t.attack.allow_fractions(serve.native_trial)
    with serve.ReplayPool(1, worker_command=local_worker_command()) as pool:
        engine = CapitalEngine(serve, pool, library, interval=True)
        with a.out.open("x", encoding="utf8") as out:
            print(json.dumps(dict(sha256=hashlib.sha256(raw).hexdigest(),
                                  seed=a.seed, start=a.start, count=a.count)), file=out)
            benchmark(lambda k: run(engine, base, recipe, k), a.seed, a.start, a.count, out)


if __name__ == "__main__":
    main()
