"""R1: time fixed decisions separately from a synthetic PyTorch inference probe."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from time import perf_counter as clock
import json
import os
import sys
import traceback

from rl.engine import CapitalEngine
from rl.verify import check, verify_orders


def stats(values):
    ordered = sorted(values)
    return dict(n=len(values), p50_ms=1000 * median(values),
                p95_ms=1000 * ordered[(95 * len(values) - 1) // 100])


class TimedWorker:
    def __init__(self, worker, totals=None):
        self.totals = totals
        self.worker = worker
        self.full_seconds = 0.
        self.polls = 0
        self.seconds = 0.

    def live_step(self, *args, **kw):
        if kw.get("buildings", True):
            start = clock()
            frame = self.worker.live_step(*args, **kw)
            self.full_seconds += clock() - start
            if self.totals is not None:
                self.totals.update(self.worker.metrics)
                self.totals["calls"] += 1
            return frame
        start = clock()
        frame = self.worker.live_step(*args, **kw)
        self.seconds += clock() - start
        self.polls += 1
        return frame


def live(engine, base, recipe, seed, state, stride, row):
    with engine.session(base, recipe, seed, state) as b:
        if hasattr(engine, "delta"):
            b.worker.delta = engine.delta
            if engine.profile:
                b.worker.metrics = {}
        timer = TimedWorker(b.worker, row["metrics"] if getattr(engine, "profile", False) else None)
        b.worker = timer
        schedule = dict(b.schedule)
        check(len(schedule) == len(b.schedule), seed, "duplicate tick")
        points = set(schedule) | {b.end}
        if stride:
            points.update(range(stride, b.end, stride))
        for target in sorted(points):
            if target <= b.tick:
                continue
            commands = [schedule[b.tick]] if b.tick in schedule else []
            start = clock()
            view = b.step(target, commands, borrow=engine.borrow)
            row["steps"].append(clock() - start)
            if row.get("digest") is not None:
                stable = {k:v for k,v in view.items() if not k.endswith("Microseconds")}
                row["digest"].update(json.dumps(stable, sort_keys=True).encode())
            if b.done:
                break
        result = b.result()
        verify_orders(b.schedule, b.sent, result, seed)
        row["full_seconds"] += timer.full_seconds
        row["ends"].append((b.tick, sorted(b.spent), result["remaining"], result["carry"]))
        row["polls"] += timer.polls
        row["poll_seconds"] += timer.seconds
        return result


def summarize(rows, elapsed):
    steps = [s for r in rows for s in r["steps"]]
    battles = sum(len(r["scores"]) for r in rows)
    return dict(seconds=elapsed, battles=battles, battles_s=battles / elapsed,
                episodes_s=len(rows) / elapsed, episode=stats([r["seconds"] for r in rows]),
                observations_s=len(steps) / elapsed, step=stats(steps) if steps else None,
                full_worker_seconds=sum(r["full_seconds"] for r in rows),
                step_seconds=sum(steps),
                polls=sum(r["polls"] for r in rows),
                poll_share=sum(r["poll_seconds"] for r in rows) / sum(r["seconds"] for r in rows))


def inference():
    import torch
    torch.set_num_threads(1)
    torch.manual_seed(42)
    nn = torch.nn
    net = nn.Sequential(nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(),
                        nn.Conv2d(32, 32, 3, stride=2, padding=1), nn.ReLU(),
                        nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(32, 128)).eval()
    out = dict(torch=str(torch.__version__), gpu=torch.cuda.get_device_name() if torch.cuda.is_available() else None)
    with torch.inference_mode():
        for device in (["cpu", "cuda"] if out["gpu"] else ["cpu"]):
            net.to(device)
            out[device] = {}
            for n in (1, 8, 32):
                x = torch.randn(n, 16, 50, 50)
                times = []
                for i in range(35):
                    start = clock()
                    net(x.to(device)).argmax(1).cpu()  # include both transfers and synchronization
                    if i >= 5:
                        times.append(clock() - start)
                out[device][n] = dict(stats(times), samples_s=n * len(times) / sum(times))
    return out


def benchmark(report, save):
    root = Path(__file__).resolve().parents[1]
    repo = Path(os.environ["ENGINE"])
    sys.path[:0] = [str(root / "sim"), str(repo / "tools/village-viewer"),
                    str(repo / "tools/clash-replay")]
    import two_attacks as t
    import serve
    from linux_runtime import local_worker_command
    from composition_library import local_catalogues

    folder = root / "scenarios/golem_quarry/baseline"

    def read(name):
        return json.loads((folder / (name + ".json")).read_text())

    base, first, second = map(read, ["base", "scenario", "second"])
    expected = read("report")["check"]
    check(set(map(int, expected)) == set(range(300000, 300032)), "seed panel")
    library = local_catalogues(t.attack.NoPortraits())["capital"]
    # Legacy batch baseline needs the existing fractional-coordinate wrapper.
    t.attack.allow_fractions(serve.native_trial)
    seeds = [300000, 300004, 300001, 300007, 300010, 300015, 300020, 300031]
    report.update(seeds=seeds, modes={}, cpu=os.cpu_count())
    with serve.ReplayPool(2, worker_command=local_worker_command()) as pool:
        engine = CapitalEngine(serve, pool, library)
        batch = t.district_battle(serve, pool, library, engine.cards)
        carry = t.carried_spells(first, engine.cards, library)

        def episode(seed, stride):
            row = dict(seed=seed, steps=[], ends=[], full_seconds=0., polls=0, poll_seconds=0., scores=[])
            start = clock()
            state = None
            for recipe in (first, second):
                if stride is None:
                    result = batch(base, recipe, seed, state)
                    check(not result["unrestored"] and (state is not None or not result["rejected"]), seed, "batch")
                    result["carry"] = carry
                else:
                    result = live(engine, base, recipe, seed, state, stride, row)
                row["scores"].append([result["stars"], result["percent"]])
                if result["percent"] == 100:
                    break
                state = dict(remaining=result["remaining"], carry=result["carry"])
            row.update(seconds=clock() - start, state=state)
            exp = expected[str(seed)]
            check(row["scores"][0] == [exp["stars"], exp["percent"]]
                  and row["scores"][-1] == [3, 100], seed, row["scores"])
            return row

        baseline, terminals = {}, {}
        modes = [("batch", None), ("commands", 0), ("stride64", 64)]
        if os.getenv("RL_INTERVAL") == "1":
            modes += [("interval_commands", 0), ("interval_stride64", 64),
                      ("interval_borrow64", 64)]
        for workers in (1, 2):
            with ThreadPoolExecutor(workers) as threads:
                for name, stride in modes:
                    engine.interval = name.startswith("interval_")
                    engine.borrow = name == "interval_borrow64"
                    list(threads.map(lambda s: episode(s, stride), seeds[:workers]))
                    start = clock()
                    rows = list(threads.map(lambda s: episode(s, stride), seeds))
                    elapsed = clock() - start
                    for row in rows:
                        if stride is not None:
                            key = (row["seed"], stride)
                            check(terminals.setdefault(key, row["ends"]) == row["ends"],
                                  key, name, "tick, spent, remaining or carry mismatch")
                            check(not engine.interval or not row["polls"], key, "unexpected polling")
                        signature = row["scores"], row["state"]
                        check(baseline.setdefault(row["seed"], signature) == signature,
                              row["seed"], name, "score or handoff mismatch")
                    report["modes"][f"{name}_{workers}"] = summarize(rows, elapsed)
                    save()
    report["simulation_ok"] = True
    save()
    report["inference"] = inference()
    report["ok"] = True


if __name__ == "__main__":
    report = dict(ok=False)
    path = Path(os.getenv("R1_REPORT", "r1-report.json"))

    def save():
        path.write_text(json.dumps(report, indent=2))

    try:
        benchmark(report, save)
    except Exception:
        report["error"] = traceback.format_exc()[-2500:]
        raise
    finally:
        save()
