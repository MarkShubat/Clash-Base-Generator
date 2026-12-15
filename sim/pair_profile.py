"""P1: compare capture costs on the exact first Golem Quarry attack."""
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from threading import local
from time import perf_counter

STAGES = ("preparation", "load", "simulation")


class Probe(local):
    """Per-thread request timings around the shared ReplayPool."""
    def __init__(self, pool):
        self.pool = pool

    def run(self, replay, ticks=(), **options):
        self.request = replay, ticks, options
        self.start = perf_counter()
        result = self.pool.run(replay, ticks, **options)
        self.stop = perf_counter()
        self.score = result["stars"], result["destruction"]
        self.native = tuple(result.get(k + "Microseconds") for k in STAGES)
        return result


def modes(ticks, options):
    ends = (0, ticks[-1])
    return {
        "A score": ((), {}),
        "B endpoints": (ends, {}),
        "C defenses": (ends, dict(defenses=True)),
        "D actors": (ends, dict(defenses=True, actor_ticks=options["actor_ticks"])),
        "E hp+visual": (ends, options),
        "F all_frames": (ticks, options),
        "G full_python": None,
    }


def profile(pool, make_battle, attack, workers, samples):
    probe = Probe(pool)
    battle = make_battle(probe)
    reference = battle(*attack)
    replay, ticks, options = probe.request
    expected = probe.score
    print(f"P1 workers={workers} samples={samples} seed={attack[2]} end={ticks[-1]} "
          f"buildings={len(ticks)} actors={len(options['actor_ticks'])} score={expected}", flush=True)
    print("mode             battles/s  p50_ms  p95_ms  request  prepare  load   sim   other   pre   post", flush=True)

    def measure(mode):
        start = perf_counter()
        if mode is None:
            output = battle(*attack)
        else:
            probe.run(replay, mode[0], **mode[1])
        stop = perf_counter()
        if probe.score != expected or (mode is None and output != reference):
            raise ValueError(f"Non-reproducible battle: {expected} vs {probe.score}, check full state")
        request = 1000 * (probe.stop - probe.start)
        stages = [v / 1000 if v is not None else None for v in probe.native]
        other = None if None in stages else request - sum(stages)
        return (1000 * (stop - start), request, *stages, other,
                1000 * (probe.start - start), 1000 * (stop - probe.stop))

    with ThreadPoolExecutor(workers) as executor:
        for label, mode in modes(ticks, options).items():
            list(executor.map(measure, [mode] * max(2, workers)))
            start = perf_counter()
            rows = list(executor.map(measure, [mode] * samples))
            rate = samples / (perf_counter() - start)
            columns = list(zip(*rows))
            columns.insert(1, [sorted(columns[0])[(95 * samples - 1) // 100]])
            values = " ".join(f"{median(c):6.2f}" if None not in c else "    --" for c in columns)
            print(f"{label:15} {rate:9.2f} {values}", flush=True)
