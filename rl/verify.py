"""Real engine regression. Run from the project root with python -m rl.verify."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import sys
import traceback

from rl.engine import CapitalEngine, Drop


def check(ok, *detail):
    if not ok:
        raise AssertionError(detail)


def verify_orders(planned, sent, result, seed):
    stop = result["tick"]
    due = [(t, d) for t, d in planned if t < stop]
    future = [t for t, _ in planned if t >= stop]
    check(sent == due, seed, "command sequence", stop, sent, due)
    if future:
        check(result["context_finished"] and result["score_finalized"]
              and (result["stars"], result["percent"]) == (3, 100),
              seed, "unfinished schedule", stop, future, result)
    return dict(stop=stop, sent=len(sent), after_finish=future)


def play(engine, base, recipe, seed, state=None, mode="exact"):
    with engine.session(base, recipe, seed, state) as b:
        if os.getenv("RL_DELTA") == "1":
            b.worker.delta = True
        if state:
            for i, _, _ in b.placed.values():
                check(abs(b.hp.get(i, 0) - state["remaining"][i]) <= engine.rules.TOLERANCE,
                      "restore", seed, i)
        initial = b.reachable()
        actors = engine.serve.native_trial.registry(engine.serve.DATABASE)[2]
        units, visuals, deployments = {}, {}, []
        schedule = dict(b.schedule)
        check(len(schedule) == len(b.schedule), "duplicate native tick")
        last = max(schedule)
        moved = None
        points = sorted({b.end, *schedule, *(t + 1 for t in schedule if t < b.end)})
        v = b.observe()
        for target in points:
            now = b.tick
            units[now] = v["actorFrame"][1]
            visuals[now] = v["actorVisualFrame"][1]
            if target <= now:
                continue
            batch = []
            if now in schedule:
                d = schedule[now]
                key, _, spell = engine.cards[d.card]
                if not spell:
                    members = engine.library["units"].get(key, {}).get("members")
                    actor = members[0]["actor"] if members else key
                    deployments.append((now, now, actor))
                if now == last and mode == "move":
                    opened = b.reachable() - initial
                    check(opened, "no open cells")
                    moved = min(opened, key=lambda p: ((p[0]-d.x)**2 + (p[1]-d.y)**2, p))
                    d = Drop(d.card, *moved)
                if now != last or mode != "omit":
                    batch.append(d)
            v = b.step(target, batch)
            if b.done:
                break
        units[b.tick] = v["actorFrame"][1]
        visuals[b.tick] = v["actorVisualFrame"][1]
        obs = dict(actorFrames=units.items(), actorVisualFrames=visuals.items())
        rejected = engine.rules.attack.rejected_deployments(obs, deployments, actors)
        check(rejected == ([last] if mode == "omit" else []), seed, mode, rejected)
        result = b.result()
        planned = [(t, d) for t, d in b.schedule if mode != "omit" or t != last]
        if mode == "move":
            check(moved is not None, seed, "move not reached")
            planned[-1] = (last, Drop(schedule[last].card, *moved))
        result["orders"] = verify_orders(planned, b.sent, result, seed)
        return dict(result, moved=moved)


def district_at(engine, base, recipe, seed, state, stop):
    """Independent batch replay, sampled at the actual live stop, after lease release."""
    t, serve = engine.rules, engine.serve
    native = serve.native_trial
    req = t.attack.request_for(t.layout.engine_board(base), recipe, engine.cards, quiet=True)
    if state:
        req.update(remaining=state["remaining"], carry=state["carry"])
    level, placed, size, margin = native.layout(req, engine.cat, serve.DATABASE)
    avatar, commands = native.compile_orders(req, engine.library, serve.DATABASE, size, margin,
                                             t.attack.LAST)
    doc = dict(level=level, defender={}, attacker=avatar, globals=native.globals_for(serve.TEMPLATE),
               calendar=dict(events=[]), timestamp=seed, end_tick=engine.end, cmd=commands)
    native.resume_district(doc, req, placed, engine.cat)
    ref = engine.pool.run(doc, [0, stop, engine.end], defenses=True)
    hp, spent = sample_at(ref, placed, stop)
    return t.district_remaining(engine.cat["modes"]["capital"], req["board"]["items"],
                                hp, spent, req.get("remaining"))


def sample_at(ref, placed, stop):
    frames = [f for f in ref["frames"] if f["tick"] == stop]
    check(len(frames) == 1, "missing or duplicate frame", stop)
    hp = {placed[b["id"]][0]: b["hp"] for b in frames[0]["buildings"] if b["id"] in placed}
    spent = {r[0] - 503_000_000 for tick, rows in ref["defenseFrames"] if tick <= stop
             for r in rows if r[2]}
    return hp, spent


def verify(report):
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
    with serve.ReplayPool(2, worker_command=local_worker_command()) as pool:
        engine = CapitalEngine(serve, pool, library, interval=os.getenv("RL_INTERVAL") == "1")
        batch = t.district_battle(serve, pool, library, engine.cards)
        carry = t.carried_spells(first, engine.cards, library)

        def compare(seed):
            ref = batch(base, first, seed)
            a = play(engine, base, first, seed)
            score = [a["stars"], a["percent"]]
            exp = expected[str(seed)]
            check(score == [ref["stars"], ref["percent"]] == [exp["stars"], exp["percent"]],
                  seed, "score", score)
            check(a["carry"] == carry, seed, "carry", a["carry"], carry)
            def compare_remaining(live, reference, phase):
                stop = live["tick"]
                aligned = reference["remaining"]
                if stop < engine.end:
                    aligned = district_at(engine, base, first if phase == "first" else second,
                                          seed, None if phase == "first" else a, stop)
                items = t.layout.engine_board(base)["board"]["items"]
                diff = [(i, items[i]["key"], x, y) for i, (x, y) in enumerate(
                    zip(live["remaining"], aligned, strict=True)) if x != y]
                check(not diff, seed, phase, stop, "index/key/live/batch", diff[:24])
                return [i for i, (x, y) in enumerate(zip(aligned, reference["remaining"], strict=True))
                        if x != y]
            compare_remaining(a, ref, "first")
            check((a["context_finished"] and a["score_finalized"] and score[1] == 100)
                  or (not a["context_finished"] and not a["score_finalized"]
                      and a["tick"] == engine.end and score[1] < 100), seed, "terminal")
            row = dict(seed=seed, first=score, tick=a["tick"])
            if score[1] < 100:
                ref2 = batch(base, second, seed, dict(remaining=ref["remaining"], carry=carry))
                b = play(engine, base, second, seed, a)
                row["changed_after_stop"] = compare_remaining(b, ref2, "second")
                row["orders2"] = b["orders"]
                row["second"] = [b["stars"], b["percent"]]
                check(row["second"] == [ref2["stars"], ref2["percent"]] == [3, 100]
                      and not ref2["unrestored"],
                      seed, "second", row)
            return row

        report["failures"] = {}
        with ThreadPoolExecutor(2) as threads:
            futures = {seed: threads.submit(compare, seed) for seed in sorted(map(int, expected))}
            for seed, future in futures.items():
                try:
                    report["runs"].append(future.result())
                except Exception:
                    report["failures"][seed] = traceback.format_exc()[-1400:]
        check(not report["failures"], "failed seeds", list(report["failures"]))
        report["moved"] = play(engine, base, first, 300004, mode="move")["moved"]
        play(engine, base, first, 300004, mode="omit")
        report["omission_confirmed"] = True
        report["ok"] = True


if __name__ == "__main__":
    report = {"runs": [], "ok": False}
    try:
        verify(report)
    except Exception:
        report["error"] = traceback.format_exc()[-3000:]
        raise
    finally:
        Path(os.getenv("R0_REPORT", "r0-report.json")).write_text(json.dumps(report, indent=2))
        print("R0", len(report["runs"]), report["ok"])
