"""R1.2. Measure full and delta frames separately from instrumented replays."""
import hashlib
import json
import os
import resource
import sys
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

from rl.benchmark import live, summarize
from rl.engine import CapitalEngine
from rl.verify import check


def read_limit(name):
    path = Path('/sys/fs/cgroup') / name
    return path.read_text().strip() if path.is_file() else None


def memory(pool):
    workers = pool.memory()
    pss = []
    for w in workers + [dict(pid=os.getpid())]:
        try:
            lines = Path(f"/proc/{w['pid']}/smaps_rollup").read_text().splitlines()
            pss.append(int(next(line for line in lines if line.startswith("Pss:")).split()[1]))
        except (OSError, StopIteration):
            pss = []
            break
    return dict(workers=workers, total_pss_kib=sum(pss) if pss else None,
                python_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                cgroup_bytes=read_limit('memory.current'), cpu_stat=read_limit('cpu.stat'))


def cpu_seconds(before, after):
    old = {w['pid']: w['cpuNs'] for w in before['workers']}
    if any(w['cpuNs'] < 0 or old.get(w['pid'], -1) < 0 for w in after['workers']):
        return None
    return sum(w['cpuNs'] - old[w['pid']] for w in after['workers']) / 1e9


def breakdown(rows):
    totals = sum((r['metrics'] for r in rows), Counter())
    # Native includes step_context. The residual also includes scheduling and pipe waits.
    totals['other_native_ns'] = totals['native_ns'] - totals['step_ns']
    totals['residual_ns'] = round(sum(r['full_seconds'] for r in rows)*1e9) - sum(
        totals[k] for k in ('native_ns', 'output_ns', 'decode_ns', 'update_ns'))
    return dict(totals)


def run(report, save):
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
    library = local_catalogues(t.attack.NoPortraits())["capital"]
    t.attack.allow_fractions(serve.native_trial)
    seeds = [300000, 300004, 300001, 300007, 300010, 300015, 300020, 300031]
    report.update(seeds=seeds, cpu=os.cpu_count(), affinity=sorted(os.sched_getaffinity(0)),
                  quota=read_limit('cpu.max'), memory_limit=read_limit('memory.max'), modes={})
    reference, hashes = {}, {}

    def episode(seed):
        row = dict(seed=seed, steps=[], ends=[], full_seconds=0., polls=0, poll_seconds=0.,
                   scores=[], metrics=Counter(), digest=hashlib.sha256() if audit else None)
        start = time.perf_counter()
        state = None
        for recipe in (first, second):
            result = live(engine, base, recipe, seed, state, 64, row)
            row["scores"].append([result["stars"], result["percent"]])
            if result["percent"] == 100:
                break
            state = dict(remaining=result["remaining"], carry=result["carry"])
        row['seconds'] = time.perf_counter()-start
        exp = expected[str(seed)]
        check(row['scores'][0] == [exp['stars'], exp['percent']] and row['scores'][-1] == [3,100],
              seed, row['scores'])
        return row

    for count in (1, 2, 3, 4, 6, 8):
        with serve.ReplayPool(count, worker_command=local_worker_command()) as pool, ThreadPoolExecutor(count) as threads:
            engine = CapitalEngine(serve, pool, library, interval=True)
            engine.borrow = True
            # Validate the complete sequence outside timed runs. Alternate order to reduce drift.
            modes = (['audit_full','audit_delta'] if count == 1 else [])
            modes += ['full','delta','delta','full']
            if count <= 2:
                modes += ['profile_full','profile_delta']
            for mode in modes:
                audit = mode.startswith('audit')
                engine.delta = mode.endswith('delta')
                engine.profile = mode.startswith('profile')
                list(threads.map(episode, seeds[:count]))
                before = memory(pool)
                cpu = time.process_time()
                start = time.perf_counter()
                rows = list(threads.map(episode, seeds))
                elapsed = time.perf_counter()-start
                cpu = time.process_time()-cpu
                after = memory(pool)
                for row in rows:
                    key = row['seed']
                    signature = row['scores'], row['ends']
                    check(reference.setdefault(key, signature) == signature and not row['polls'],
                          key, mode, count, 'terminal mismatch')
                    if audit:
                        digest = row['digest'].hexdigest()
                        check(hashes.setdefault(key, digest) == digest, key, 'frame mismatch')
                if audit:
                    report['frame_audit'] = dict(mode=mode, hashes=hashes)
                else:
                    summary = summarize(rows, elapsed)
                    native = cpu_seconds(before, after)
                    summary.update(before=before, after=after, python_cpu_s=cpu, worker_cpu_s=native,
                                   cores=(native+cpu)/elapsed if native is not None else None)
                    if engine.profile:
                        summary['timings'] = breakdown(rows)
                        check(not engine.delta or summary['timings'].get('deltas'), 'delta inactive')
                    report['modes'].setdefault(f'{mode}_{count}', []).append(summary)
                save()
    report['obs_s'] = {k: median(x['observations_s'] for x in v)
                       for k,v in report['modes'].items() if not k.startswith('profile')}
    report['ok'] = True


if __name__ == '__main__':
    report = dict(ok=False)
    def save():
        Path(os.environ['R1_REPORT']).write_text(json.dumps(report, indent=2))
    try:
        run(report, save)
    except Exception:
        report['error'] = traceback.format_exc()[-3500:]
        raise
    finally:
        save()
