"""Golem Quarry. Без аргументов выполняется только проверка C4."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import random
import sys
from time import monotonic
from pathlib import Path

import two_attacks as district
import army
import army_genome
import base_genome
import drops
import layout
import storage
import zone
from pair_arena import Arena, digest

ROOT = district.ROOT
BASELINE = ROOT / "scenarios/golem_quarry/baseline"


class Search:
    def __init__(self, arena, cells, cfg, limits):
        self.arena, self.cells, self.cfg, self.limits = arena, cells, cfg, limits
        self.reference = layout.read_json(BASELINE / "base.json")
        self.baseline = [drops.mark_late(layout.read_json(BASELINE / name), cells(self.reference),
                                         limits["spells"]) for name in ("scenario.json", "second.json")]

    def random_base(self, rng):
        for _ in range(self.cfg["cycle"]["attempts"]):
            base = base_genome.random_base(rng, self.reference, self.cfg)
            if base and len(self.cells(base)) >= self.cfg["min_deploy_cells"]:
                return base
        raise ValueError("Не удалось создать стартовую базу")

    def random_pair(self, rng, base):
        name, items, _ = layout.board_of(base)
        return [army_genome.random_recipe(rng, name, items, f"wave{i}", self.limits,
                                          self.cfg["random_attack"], self.cells(base)) for i in (1, 2)]

    def check(self):
        rng = random.Random(1)
        seed = district.SEED
        p, hp, bad = self.arena.trial(self.reference, self.baseline, seed)
        print(f"Эталон {seed}: {p}% HP={hp} отказы={bad}")
        failed = p != 100 or any(bad)
        base = self.random_base(rng)
        for i in range(5):
            pair = self.random_pair(rng, base)
            result = self.arena.trial(base, pair, seed + i)
            print(f"Пара {i+1}: {result[0]}% HP={result[1]} отказы={result[2]}", flush=True)
            failed |= any(result[2])
        if failed:
            raise SystemExit("C4: нужна проверка результатов")
        print("C4: OK")

    def start(self, seed):
        rng = random.Random(seed)
        params = self.cfg["cycle"]
        bases = [self.random_base(rng) for _ in range(params["bases"])]
        pairs = [self.baseline] + [self.random_pair(rng, bases[0]) for _ in range(params["pairs"] - 1)]
        return dict(generation=0, bases=bases, hall=pairs, seed=seed, config=self.cfg, limits=self.limits)

    def step(self, state, workers=1):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return self._step(state, pool)

    def _step(self, state, pool):
        params = self.cfg["cycle"]
        gen = state["generation"] + 1
        rng = random.Random(f"{state['seed']}/{gen}")
        seeds = range(params["seed_from"], params["seed_from"] + params["seeds"])
        bases, hall = state["bases"].copy(), state["hall"].copy()
        for base in state["bases"]:
            child = base_genome.mutate(rng, base, params["radius"], params["changes"], self.cfg)
            if child and len(self.cells(child)) >= self.cfg["min_deploy_cells"]:
                bases.append(child)

        parents = {digest(b) for b in state["bases"]}
        mutants = {digest(b) for b in bases} - parents
        attacks = set()
        evaluated = {}

        def batch(base, pairs, cells):
            # Submit each distinct evaluation once. Consume in input order for ties.
            jobs = []
            base_key = digest(base)
            for pair in pairs:
                fixed = [drops.snap(r, cells, self.limits["spells"]) for r in pair]
                key = base_key, digest(fixed)
                if key not in evaluated:
                    evaluated[key] = pool.submit(self.arena.evaluate, base, fixed, seeds)
                jobs.append((evaluated[key], fixed))
            return [(*job.result(), fixed) for job, fixed in jobs]

        target = bases[0]
        cells = self.cells(target)
        if gen > params["warmup"]:
            ranked = []
            parents_rows = batch(target, hall, cells)
            children = []
            for pair, (_, bad, _, _) in zip(hall, parents_rows):
                child = pair.copy()
                i = rng.randrange(2)
                child[i] = army_genome.mutate(rng, pair[i], self.limits, self.cfg["army_mutation"],
                                               params["time"], params["distance"], params["share"], cells, bad[i])
                if digest(child) != digest(pair):
                    attacks.add(digest(child))
                children.append(child)
            child_rows = batch(target, children, cells)
            for pair, parent_row, child, child_row in zip(hall, parents_rows, children, child_rows):
                ranked.extend([(parent_row[0], pair), (child_row[0], child)])
            ranked.sort(key=lambda x: x[0], reverse=True)
            unique = {digest([r["orders"] for r in pair]): pair for _, pair in ranked}
            hall = list(unique.values())[:self.cfg["storage"]["hall_attacks"]]

        results = []
        for base in bases:
            cells = self.cells(base)
            rows = batch(base, hall, cells)
            worst = max(range(len(hall)), key=lambda i: rows[i][0])
            score = rows[worst][0]
            results.append((score[1:], dict(base=base, pair=rows[worst][3], score=score,
                                            full=sum(r[2] for r in rows) / len(rows))))
        results.sort(key=lambda row: row[0])
        winners = [entry["base"] for _, entry in results[:params["bases"]]]
        selected = len(mutants & {digest(b) for b in winners})
        self.stats = (f"new_bases={len(mutants)} kept={selected} new_pairs={len(attacks)} "
                      f"leader_changed={int(digest(winners[0]) != digest(state['bases'][0]))}")
        return dict(state, generation=gen, bases=winners, hall=hall), results


def run(search, folder, count, resume, seed, workers=1):
    settings = search.cfg["storage"]
    path = folder / "state.json"
    if resume:
        state = layout.read_json(path)
        if state["config"] != search.cfg or state["limits"] != search.limits:
            raise ValueError("Конфигурация изменилась")
    else:
        if folder.exists() and any(folder.iterdir()):
            raise ValueError("Папка занята. Для продолжения добавьте --resume")
        state = search.start(seed)
        storage.save_generation(folder, 0, state, settings["keep_states"])
    for _ in range(count):
        start = monotonic()
        before = search.arena.battles
        gen = state["generation"] + 1

        def progress(total):
            print(f"\r{gen} battles={total-before} elapsed={monotonic()-start:.1f}s",
                  end="", file=sys.stderr, flush=True)

        live = sys.stderr.isatty()
        if live:
            search.arena.progress = progress
        try:
            state, results = search.step(state, workers)
        finally:
            if live:
                search.arena.progress = None
                print("\r" + " " * 55 + "\r", end="", file=sys.stderr, flush=True)
        gen = state["generation"]
        best = results[0][1]
        line = f"{gen} score={best['score']} 100%={best['full']:.1%}"
        elapsed = monotonic() - start
        battles = search.arena.battles - before
        line += (f" battles={battles} elapsed={elapsed:.1f}s "
                 f"battles/s={battles/max(elapsed, 1e-9):.2f} workers={workers} "
                 f"{search.stats}")
        storage.keep_best(folder, results, settings["elite_bases"])
        storage.save_generation(folder, gen, state, settings["keep_states"])
        with (folder / "metrics.log").open("a") as stream:
            print(line, file=stream)
        print(line, flush=True)
        if storage.folder_mb(folder) > settings["folder_warn_mb"]:
            print("ВНИМАНИЕ: превышен размер папки прогона")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generations", type=int, default=0)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--run", default="gq")
    parser.add_argument("--workers", type=int, default=1, help="Число параллельных исполнителей движка")
    parser.add_argument("--profile", type=int, metavar="N",
                        help="P1: N замеров каждого режима на одном и заданном числе workers")
    args = parser.parse_args()
    if args.profile is not None and (args.profile < args.workers or args.generations or args.resume):
        parser.error("--profile требует N >= workers и несовместим с --generations и --resume")
    if args.workers < 1:
        parser.error("--workers должен быть положительным")
    if not args.run.isidentifier() or args.generations < 0 or (args.resume and not args.generations):
        parser.error("Нужно простое имя прогона, для --resume задайте число поколений")
    engine = Path(os.environ["ENGINE"])
    sys.path[:0] = [str(engine / "tools/village-viewer"), str(engine / "tools/clash-replay")]
    import serve
    from composition_library import local_catalogues

    district.attack.allow_fractions(serve.native_trial)
    library = local_catalogues(district.attack.NoPortraits())["capital"]
    cards = district.attack.resolve_cards(library)
    cfg, limits = base_genome.load(), army.load()
    mismatch = army.carry_mismatch(library, cards, limits)
    if mismatch:
        raise SystemExit(f"ВНИМАНИЕ, перенос заклинаний: {mismatch}")
    catalogue = serve.village_editor.catalogue()[0]

    def cells(base):
        return zone.reachable(catalogue, layout.engine_board(base)["board"])

    command = serve.linux_worker_command(archive=Path(os.environ["CLASH_TRIAL_RUNTIME"]),
                                         bundle=serve.PREPARED_BUNDLE)
    if args.profile is not None:
        from pair_profile import profile

        def make_battle(probe):
            return district.district_battle(serve, probe, library, cards, survivors=True)

        search = Search(None, cells, cfg, limits)
        attack = (search.reference, search.baseline[0], district.SEED)
        for workers in dict.fromkeys((1, args.workers)):
            with serve.ReplayPool(workers, worker_command=command) as pool:
                profile(pool, make_battle, attack, workers, args.profile)
        return
    with serve.ReplayPool(args.workers, worker_command=command) as pool:
        battle = district.district_battle(serve, pool, library, cards, survivors=True)
        arena = Arena(battle, lambda r: district.carried_spells(r, cards, library),
                      cfg["storage"]["cache_entries"])
        search = Search(arena, cells, cfg, limits)
        if args.generations:
            run(search, ROOT / "data/interim/pairs" / args.run, args.generations, args.resume, args.seed, args.workers)
        else:
            search.check()


if __name__ == "__main__":
    main()
