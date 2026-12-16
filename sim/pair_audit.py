"""Independent replay checks. Never read or update the training population."""
from concurrent.futures import ThreadPoolExecutor
from statistics import mean, median, pstdev

import layout
import storage
import two_attacks as district
from pair_arena import digest


def replay(arena, base, pair, seed):
    # Intentionally bypass BOTH caches, including the first wave.
    a, b = district.two_attacks(arena.battle, base, *pair, seed, arena.carry(pair[0]))
    errors = district.problems(a, b)
    if errors:
        raise ValueError(errors)
    return dict(seed=seed, first=a["percent"], percent=b["percent"],
                stars=b["stars"], remaining_hp=b["building_hp"],
                rejected=[a["rejected"], b["rejected"]],
                fingerprint=digest([a, b]).hex())


def check_repeat(arena, base, pair, seed):
    row = replay(arena, base, pair, seed)
    if row != replay(arena, base, pair, seed):
        raise ValueError(f"Неповторимый бой на seed {seed}. Кэш пар не включён.")
    return row


def audit(arena, folder, generations, workers, start, engine, samples=100):
    for gen in generations:
        source = folder / "champions" / f"{gen:06d}.json"
        doc = layout.read_json(source)
        base = doc["base"]
        # Early files have no seed metadata. Recover the verification panel
        # only from the corresponding confirmation event, never from a later state.
        verify = doc.get("verify_seed")
        log = folder / "metrics.log"
        if verify is None and log.is_file():
            for line in log.read_text().splitlines():
                if line.startswith(f"{gen} ") and "event=confirmed " in line:
                    verify = int(line.split("verify_seed=")[1].split()[0])
        index = folder / "legacy_verify_seeds.json"
        if verify is None and index.is_file():
            verify = layout.read_json(index).get(str(gen))
        if (verify is None or samples < 1 or start < 1 or start + samples > 10_000_000
                or (verify < 10_000_000 and start <= verify + 2)
                or (verify >= 10_000_000 and start < doc.get("training_stop", 700_000))):
            raise ValueError("Неизвестна исходная панель или пересечение seed")
        pairs = {digest(p): p for p in [doc["pair"], *doc.get("champions", [])]}
        for key, pair in pairs.items():
            def run_one(seed):
                return replay(arena, base, pair, seed)
            original = [check_repeat(arena, base, pair, verify)]
            original.extend(run_one(s) for s in range(verify+1, verify+3))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                rows = list(pool.map(run_one, range(start, start + samples)))
            values = [r["percent"] for r in rows]
            summary = dict(clears=sum(r["percent"] == 100 and not any(r["rejected"]) for r in rows),
                           rejected_trials=sum(any(r["rejected"]) for r in rows),
                           mean=mean(values), median=median(values), minimum=min(values),
                           maximum=max(values), stddev=pstdev(values))
            summary["samples"] = samples
            suffix = "" if samples == 100 else f"-{samples}"
            out = folder / "audit" / f"{gen:06d}-{key.hex()[:12]}-{start}{suffix}.json"
            storage.save_json(out, dict(generation=gen, engine=engine, base=base, pair=pair,
                                        original=original, repeat_ok=True, summary=summary, rows=rows))
            print(f"{out.name} valid_clears={summary['clears']}/{samples} "
                  f"mean={summary['mean']:.2f} rejected_trials={summary['rejected_trials']}", flush=True)
