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
import pair_islands
import human_hall
import pair_audit
import pair_defense as defense
import base_genome
import drops
import layout
import storage
import zone
from pair_arena import Arena, digest

ROOT = district.ROOT
BASELINE = ROOT / "scenarios/golem_quarry/baseline"


class Search:
    humans = ()
    reference = None

    def __init__(self, arena, cells, cfg, limits):
        self.arena, self.cells, self.cfg, self.limits = arena, cells, cfg, limits
        self.reference = layout.read_json(BASELINE / "base.json")
        self.baseline = [drops.mark_late(layout.read_json(BASELINE / name), cells(self.reference),
                                         limits["spells"]) for name in ("scenario.json", "second.json")]

    @property
    def proposal_cfg(self):
        # Check the reachable zone after generation, keeping checkpoint config intact.
        return dict(self.cfg, min_deploy_cells=0)

    def random_base(self, rng):
        for _ in range(self.cfg["cycle"]["attempts"]):
            base = base_genome.random_base(rng, self.reference, self.proposal_cfg)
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
        p, hp, bad, _ = self.arena.trial(self.reference, self.baseline, seed)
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
        phase = state.get("phase", "ATTACK")
        age = state.get("phase_generation", 0) + 1
        cycle = state.get("cycle", 1)
        stalled = state.get("stagnation", 0)
        champions = state.get("champions", []).copy()
        target = state["bases"][0]
        hall = state["hall"].copy()
        width = params["seeds"]
        # Reserve the old training and verification seeds for legacy defense.
        epoch = (gen - 1) // 15 + cycle - 1
        start = params["seed_from"] + width + 3 + epoch * (2 * width + 3)
        train = range(start, start + width)
        verify = start + 2 * width
        if phase == "ATTACK" and state.get("adaptive"):
            # Disjoint from training, offline audits, and defense validation.
            verify = 10_000_000 + 3 * gen
            if verify + 3 > defense.TRAIN.start or start + 2 * width > 10_000_000:
                raise ValueError("Исчерпан диапазон seed для атаки")
        if phase == "DEFENSE":
            verify = state.get("verify_seed", params["seed_from"] + width)
        check = range(verify, verify + 3)
        policy = state.get("defense")
        tournament = policy and policy["objective"] == "tournament"
        track_stars = tournament or (policy and phase == "DEFENSE")
        counts = {"train": [0, 0], "review": [0, 0], "verify": [0, 0]}
        jobs = {}
        totals = [0, 0]

        defense_train = defense.training_seeds(state)

        def submit(base, pairs, seeds):
            cells = self.cells(base)
            pending = []
            for pair in pairs:
                fixed = (defense.prepare(pair, cells, self.limits["spells"])
                         if policy and phase == "DEFENSE" else
                         [drops.snap(r, cells, self.limits["spells"]) for r in pair])
                key = digest(base), digest(fixed), seeds
                fresh = key not in jobs
                if fresh:
                    jobs[key] = pool.submit(self.arena.evaluate, base, fixed, seeds,
                                            **({"stars": True} if track_stars else {}))
                pending.append((jobs[key], fixed, fresh))
            return pending

        def collect(pending, seeds):
            rows = []
            for job, fixed, fresh in pending:
                score, bad, full = job.result()
                if fresh:
                    totals[0] += round(full * len(seeds))
                    totals[1] += len(seeds)
                    stage = "verify" if seeds == check else "train" if seeds == train else "review"
                    if policy and phase == "DEFENSE":
                        stage = ("train" if seeds == defense_train else
                                 "review" if seeds == defense.TRAIN else "verify")
                    counts[stage][0] += round(full * len(seeds))
                    counts[stage][1] += len(seeds)
                rows.append((score, bad, full, fixed))
            return rows

        def batch(base, pairs, seeds):
            return collect(submit(base, pairs, seeds), seeds)

        def schedule_panel(bases, pairs, seeds):
            # Only the coordinator waits. All bases share the existing worker pool.
            pending = [submit(base, pairs, seeds) for base in bases]
            return [collect(group, seeds) for group in pending]

        rank = pair_islands.rank

        def confirmed(row):
            return row[0][0] == 0 and pair_islands.success(row) >= 2 / 3

        def entry(base, rows):
            best = max(rows, key=rank)
            return dict(base=base, pair=best[3], score=best[0],
                        full=sum(r[2] for r in rows) / len(rows))

        next_state = dict(state, generation=gen, phase=phase, phase_generation=age,
                          cycle=cycle, champions=champions)
        new_pairs = new_bases = 0
        event = "-"
        details = ""
        human = phase == "ATTACK" and self.humans and state.get("human_clock", 0) >= human_hall.PERIOD - 1
        if human:
            human_id, base, ranked, details, new_pairs = human_hall.train(
                self, state, next_state, rng, batch, train)
            age = next_state["phase_generation"]
            results = [(rank(ranked[0]), dict(entry(base, ranked), human_id=human_id))]
            event = "human_training"
        elif phase == "ATTACK":
            if self.humans:
                next_state["human_clock"] = state.get("human_clock", 0) + 1
            next_state.pop("human_guest", None)
            ranked, islands, resets, details, new_pairs = pair_islands.evolve(
                self, state, rng, target, batch, train, age)
            if state.get("human_guest"):
                guest = [drops.snap(r, self.cells(target), self.limits["spells"]) for r in state["human_guest"]]
                migrated = any(pair_islands.identity(guest) == pair_islands.identity(p)
                               for p in islands[0]["pairs"])
                details += f" human_retained={int(migrated)}"
            if state.get("adaptive"):
                next_state["openings"] = self.openings or state.get("openings", [])
            if resets:
                event = "restart_islands_" + "_".join(map(str, resets))
            limit = self.cfg["storage"]["hall_attacks"]
            hall = [r[3] for r in ranked[:limit]]
            best = entry(target, ranked)
            results = [(rank(ranked[0]), best)]
            peak = rank(ranked[0])
            previous = state.get("peak", []) if state.get("panel") == start else []
            next_state["panel"] = start
            stalled = stalled + 1 if peak <= tuple(previous) and len(previous) == len(peak) else 0
            damage_stall = (state.get("damage_stagnation", 0) + 1
                            if peak[:3] <= tuple(previous[:3]) else 0)
            next_state.update(peak=list(peak), stagnation=stalled, hall=hall, islands=islands,
                              damage_stagnation=damage_stall)
            details = f" damage_stagnation={damage_stall} fitness_stagnation={stalled} {details}"
            candidates = [r[3] for r in ranked if r[0][0] == 0 and pair_islands.success(r) > 0]
            if state.get("adaptive"):
                # Do not reroll an unchanged recipe on the same layout and objective.
                context = digest([target, bool(tournament)]).hex()
                seen = set(state.get("checked_pairs", [])) if state.get("checked_base") == context else set()
                fresh = [p for p in candidates if pair_islands.identity(p).hex() not in seen]
                details += f" verify_skipped={len(candidates)-len(fresh)}"
                candidates = fresh
                seen.update(pair_islands.identity(p).hex() for p in candidates)
                next_state.update(checked_base=context, checked_pairs=sorted(seen))
            wins = [r for r in batch(target, candidates, check) if confirmed(r)]
            if wins:
                winner = max(wins, key=rank)
                best.update(pair=winner[3], score=winner[0], verified=pair_islands.success(winner))
                known = {digest(p) for p in champions}
                for row in ([winner] if tournament else wins):
                    if digest(row[3]) not in known:
                        champions.append(row[3])
                        known.add(digest(row[3]))
                hall[:] = ([winner[3]] + [p for p in hall if p != winner[3]])[:limit]
                next_state.update(phase="DEFENSE", verify_seed=verify, phase_generation=0, stagnation=0, peak=[])
                event = "confirmed"
                next_state.pop("islands")
                next_state.pop("openings", None)
                origin = self.origins[pair_islands.identity(winner[3])]
                sources = self.attack_sources.get(pair_islands.identity(winner[3]), ["parent"])
                details += f" confirmed_origin={origin} confirmed_sources={','.join(sources)}"
                best["confirmed_sources"] = sources
                best["winning_origins"] = [
                    dict(pair=pair_islands.identity(r[3]).hex(), island=self.origins[pair_islands.identity(r[3])],
                         sources=self.attack_sources.get(pair_islands.identity(r[3]), ["parent"]))
                    for r in wins]
                best.update(verify_seed=verify, origin=origin, training_stop=train.stop + width)
                if policy:
                    best.update(objective=policy["objective"])
                    details += " breached=1"
                next_state["damage_stagnation"] = 0
        elif phase == "DEFENSE" and policy:
            results, event, stalled, new_bases, details = defense.step(self, next_state, rng, batch, schedule_panel)
        elif phase == "DEFENSE":
            # Keep the winning attack and every historical champion fixed.
            panel = list({digest(p): p for p in hall + champions}.values())
            bases = state["bases"].copy()
            for base in state["bases"]:
                child = base_genome.mutate(rng, base, params["radius"], params["changes"], self.proposal_cfg)
                if child and len(self.cells(child)) >= self.cfg["min_deploy_cells"]:
                    bases.append(child)
                    new_bases += 1
            results = []
            for base in bases:
                rows = batch(base, panel, check)
                # A rejected command must not turn a full clear into a defensive win.
                key = max(rank(r)[1:] for r in rows)
                record = entry(base, rows)
                strongest = max(rows, key=lambda r: rank(r)[1:])
                record.update(pair=strongest[3], score=strongest[0], verified=strongest[2])
                results.append((key, record))
            results.sort(key=lambda row: row[0])
            next_state["bases"] = [e["base"] for _, e in results[:params["bases"]]]
            if results[0][0][0] < 2 / 3:
                next_state.update(phase="ATTACK", phase_generation=0, cycle=cycle+1,
                                  stagnation=0, peak=[])
                event = "held"
        else:
            raise ValueError(f"Unknown phase: {phase}")
        changed = digest(next_state["bases"][0]) != digest(target)
        self.stats = (f"phase={phase} phase_generation={age} cycle={cycle} "
                      f"next_phase={next_state['phase']} event={event} stagnation={stalled} "
                      f"clears={totals[0]}/{totals[1]} champions={len(champions)} "
                      f"new_bases={new_bases} new_pairs={new_pairs} leader_changed={int(changed)} {details.lstrip()}")
        if policy and phase == "DEFENSE":
            verify = results[0][1].get("validation_start", "-")
        self.stats += f" panel={start if phase == 'ATTACK' else '-'} verify_seed={verify}"
        self.stats += "".join(f" {stage}_clears={wins}/{n}" for stage, (wins, n) in counts.items())
        if policy:
            self.stats += f" defense={policy['mode']} objective={policy['objective']} target={policy['target']}"
            if track_stars:
                self.stats += f" stars={results[0][1]['score'][4]:.3f}"
        self.stats += f" human_bases={len(self.humans)}"
        self.event = event
        return next_state, results


def run(search, folder, count, resume, seed, workers=1, adaptive=False, no_pair_cache=False, options=None):
    settings = search.cfg["storage"]
    path = folder / "state.json"
    if resume:
        state = layout.read_json(path)
        # Only the two retired deployment defaults may differ on an old run.
        old = state["config"]
        settings_old = old.get("random_attack", {})
        if settings_old.get("points") == 3 and settings_old.get("drop_ticks") == 600:
            settings_new = {k: v for k, v in settings_old.items() if k not in ("points", "drop_ticks")}
            if dict(old, random_attack=settings_new) == search.cfg and state["limits"] == search.limits:
                backup = folder / "pre_deployment" / "state.json"
                if not backup.exists():
                    storage.save_json(backup, state)
                state["config"] = search.cfg
        if state["config"] != search.cfg or state["limits"] != search.limits:
            raise ValueError("Конфигурация изменилась")
    else:
        if folder.exists() and any(folder.iterdir()):
            raise ValueError("Папка занята. Для продолжения добавьте --resume")
        state = search.start(seed)
        storage.save_generation(folder, 0, state, settings["keep_states"])
    if state.get("adaptive", 0) not in (0, 1):
        raise ValueError("Неизвестная версия адаптивного поиска")
    if adaptive and not state.get("adaptive"):
        if resume:
            backup = folder / "pre_adaptive" / "state.json"
            if not backup.exists():
                storage.save_json(backup, state)
        state["adaptive"] = 1
    if state.get("adaptive"):
        search.arena.result_limit = 0
        if not no_pair_cache:
            # Probe a real two-wave reference from scratch each time the process starts.
            pair_audit.check_repeat(search.arena, search.reference, search.baseline, district.SEED)
            search.arena.result_limit = settings["cache_entries"] * 4
        print(f"adaptive=1 pair_cache_limit={search.arena.result_limit}", flush=True)
    if resume:
        # Some historical formats overlap. Snapshot once per applicable migration.
        migrations = {"pre_rotation": "panel" not in state,
                      "pre_dragons": len(state.get("islands", [])) == 8,
                      "pre_meta": len(state.get("islands", [])) == 4,
                      "pre_islands": "islands" not in state and state.get("phase") == "ATTACK"
                                     and "cycle" not in state,
                      "legacy": "phase" not in state}
        for name, applies in migrations.items():
            backup = folder / name / "state.json"
            if applies and not backup.exists():
                if name == "legacy":
                    for old in folder.glob("elite_*.json"):
                        storage.save_json(backup.parent / old.name, layout.read_json(old))
                storage.save_json(backup, layout.read_json(path))
    if options is not None or state.get("adaptive") or "defense" in state:
        if resume and "defense" not in state:
            backup = folder / "pre_defense" / "state.json"
            if not backup.exists():
                storage.save_json(backup, layout.read_json(path))
        defense.configure(state, options or {})
        print("defense", state["defense"], flush=True)
    if search.reference is not None:
        search.humans = human_hall.discover(search.reference, search.cells)
    print(f"human_bases={len(search.humans)}", flush=True)
    if not search.humans:
        state.pop("human_guest", None)
    for _ in range(count):
        start = monotonic()
        previous_count = len(state.get("champions", []))
        before = search.arena.battles
        if state.get("adaptive"):
            hits, misses = search.arena.hits, search.arena.misses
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
        if state.get("adaptive"):
            line += (f" adaptive=1 cache_hits={search.arena.hits-hits}"
                     f" cache_misses={search.arena.misses-misses}")
        if search.event == "human_training":
            key = best["human_id"][:12]
            storage.save_json(folder / "human" / f"{key}.json", dict(best, generation=gen))
        else:
            storage.save_json(folder / "best_base.json", best["base"])
            storage.save_json(folder / "best_attack.json", best["pair"])
        if "profile" in best:
            defense.save(folder, state, best, search.event)
        if search.event == "confirmed":
            storage.save_json(folder / "champions" / f"{gen:06d}.json",
                              dict(best, cycle=state["cycle"],
                                   champions=state["champions"][previous_count:]))
        if search.event.startswith("restart_islands_"):
            storage.save_json(folder / "diagnostics" / f"{gen:06d}.json",
                              dict(best, generation=gen, stats=search.stats, peak=state["peak"]))
        if search.event != "human_training":
            storage.keep_best(folder, results, settings["elite_bases"])
        storage.save_generation(folder, gen, state, settings["keep_states"])
        storage.record_metrics(folder, line)
        fields = dict(field.split("=", 1) for field in search.stats.split() if "=" in field)
        event = "" if search.event == "-" else " " + search.event
        if "focus" in fields:
            event += f" {fields['focus']} stall={fields['stagnation']}"
        if stars := fields.get("stars"):
            event += f" {stars}★"
        print(f"{gen} C{fields['cycle']} {fields['phase']} {fields['phase_generation']} "
              f"{best['score'][1]:.1f}% V={fields['verify_clears']} {elapsed:.1f}s{event}",
              flush=True)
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
    parser.add_argument("--adaptive", action="store_true", help="Включить 10 островов и сохранить режим")
    parser.add_argument("--reinforce-weight", type=int, choices=(1, 2), default=2,
                        help="Вес доступных подкреплений в adaptive на этот запуск (1 — контроль)")
    parser.add_argument("--no-pair-cache", action="store_true", help="Отключить кэш пар на этот запуск")
    parser.add_argument("--audit", nargs="+", type=int, metavar="GEN",
                        help="Проверить сохранённых чемпионов отдельно от обучения")
    parser.add_argument("--audit-start", type=int)
    parser.add_argument("--defense", dest="mode", choices=("adaptive", "manual", "sequential"))
    parser.add_argument("--objective", choices=("clear", "tournament"))
    parser.add_argument("--focus", help="golem, sparky, ground, hybrid, dragons, champion:1, all")
    parser.add_argument("--sequence", nargs="+")
    parser.add_argument("--target", type=float)
    parser.add_argument("--tolerance", type=float)
    parser.add_argument("--patience", type=int)
    parser.add_argument("--defense-feedback", dest="feedback", action=argparse.BooleanOptionalAction,
                        default=None, help="Направленные мутации по тренировочным боям островов защиты")
    parser.add_argument("--defense-islands", dest="islands", action=argparse.BooleanOptionalAction,
                        default=None)
    parser.add_argument("--audit-defense", nargs="+", choices=("current", "human", "clear", "tournament",
                        "universal", *defense.pair_meta.NAMES))
    parser.add_argument("--fresh-recipes", action="store_true", help="Новые пары для --audit-defense")
    parser.add_argument("--samples", type=int)
    args = parser.parse_args()
    if args.samples is None:
        args.samples = 100 if args.audit else 10
    if args.samples < 1:
        parser.error("--samples должен быть положительным")
    if args.fresh_recipes and not args.audit_defense:
        parser.error("--fresh-recipes требует --audit-defense")
    if args.audit_start is None:
        args.audit_start = 800000 if args.audit_defense else 700000
    if args.audit_defense and (args.profile is not None or args.audit or args.generations or args.resume
                               or args.adaptive or args.samples < 1 or args.audit_start < 1
                               or args.audit_start + args.samples > 10_000_000):
        parser.error("Для --audit-defense нужен отдельный запуск и свободный диапазон seed")
    options = {k: vars(args)[k] for k in defense.DEFAULTS if vars(args)[k] is not None}
    if options and not args.generations:
        parser.error("Для защиты укажите --generations")
    if args.focus and args.sequence:
        parser.error("Выберите --focus или --sequence")
    if args.focus or args.sequence:
        mode = "manual" if args.focus else "sequential"
        if options.setdefault("mode", mode) != mode:
            parser.error("Параметр специализации не соответствует режиму")
    if args.audit and (args.profile is not None or args.generations or args.resume or args.adaptive
                       or min(args.audit) < 1 or args.audit_start < 1 or args.audit_start + args.samples > 10_000_000):
        parser.error("--audit требует положительные номера и отдельный запуск")
    if (args.adaptive or args.no_pair_cache) and not args.generations:
        parser.error("Для настройки поиска укажите --generations")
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
        battle = district.district_battle(serve, pool, library, cards, survivors=True, trace=bool(args.generations or args.audit_defense))
        arena = Arena(battle, lambda r: district.carried_spells(r, cards, library),
                      cfg["storage"]["cache_entries"])
        search = Search(arena, cells, cfg, limits)
        folder = ROOT / "data/interim/pairs" / args.run
        search.after_cells = lambda base, dead: zone.reachable(
            catalogue, layout.engine_board(base)["board"], dead)
        if args.audit_defense:
            if "human" in args.audit_defense:
                search.humans = human_hall.discover(search.reference, search.cells)
            defense.audit(search, folder, args.audit_defense, args.workers, args.audit_start,
                          args.samples, fresh=args.fresh_recipes)
        elif args.audit:
            import subprocess
            version = subprocess.run(["git", "-C", str(engine), "rev-parse", "HEAD"],
                                     capture_output=True, text=True).stdout.strip() or "unknown"
            pair_audit.audit(arena, folder, args.audit, args.workers, args.audit_start, version, args.samples)
        elif args.generations:
            search.reinforce_weight = args.reinforce_weight
            run(search, folder, args.generations, args.resume, args.seed, args.workers,
                args.adaptive or not args.resume, args.no_pair_cache, options or None)
        else:
            search.check()


if __name__ == "__main__":
    main()
