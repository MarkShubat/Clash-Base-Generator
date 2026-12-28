"""Offline staging for E7.2 and R26. Run with trainer and trainer/tools on PYTHONPATH."""
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from rl import terrain, panel26, raid22


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def stage(root, states):
    """Build a candidate in memory. Never modify the active snapshot."""
    root = Path(root)
    entries = read(root / "catalog.json")["entries"]
    manifest = {e["path"]: e for e in entries}
    actual = {p.relative_to(root).as_posix() for p in
              (root / "hall_of_fame").glob("**/*.json") if "archive" not in p.relative_to(root).parts}
    if actual != set(manifest) or len(entries) != len(manifest):
        raise ValueError("catalog mismatch")
    incoming = sorted((root / "inbox").glob("*/*.json"))
    paths = [root / key for key in sorted(actual)] + incoming
    pools = {s: ({}, {}, {}) for s in terrain.IDS}
    families, geometries, skipped = {}, {}, []
    for path in paths:
        rel = path.relative_to(root)
        new = rel.parts[0] == "inbox"
        try:
            slug = rel.parts[1]
            doc = read(path)
            if not terrain.valid(slug, doc):
                raise ValueError("inventory or geometry")
            bid = terrain.ident(doc)
            meta = doc.get("collection", {})
            base = manifest.get(rel.as_posix(), meta)
            split = "validation" if rel.parent.name == "validation" else "train"
            expected = "inbox" if new else split
            if (base["district"] != slug or base["split"] != expected or
                    not base["family"] or not isinstance(base["family"], str) or
                    (new and meta.get("quality") != "verified") or
                    any(meta.get(k, base[k]) != base[k] for k in ("district", "family", "split"))):
                raise ValueError("metadata mismatch")
            row = dict(name=path.stem, family=base["family"], default=path.stem == slug+"_default")
            for key in ("source", "difficulty", "author"):
                row[key] = meta.get("verified"+key.title(), base.get(key))
            if not row["source"] or (new and row["default"]):
                raise ValueError("invalid source or default")
            # Ignore trap placement and building levels when checking same-layout variants.
            def footprint(item):
                return item["key"], item["x"], item["y"]
            shape = slug, tuple(sorted(footprint(i) for i in terrain.items(doc)
                                      if terrain.CAT[i["key"]]["kind"] != "trap"))
            train, held, boards = pools[slug]
            if bid in boards:
                raise ValueError("duplicate board")
            if any(v["name"] == row["name"] for v in [*train.values(), *held.values()]):
                raise ValueError("name collision")
            if families.get(row["family"], split) != split:
                raise ValueError("family crosses split")
            if geometries.get(shape, row["family"]) != row["family"]:
                raise ValueError("layout belongs to another family")
            families[row["family"]] = split
            geometries[shape] = row["family"]
            boards[bid] = terrain.L.engine_board(doc)
            (held if split == "validation" else train)[bid] = row
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            if not new:
                raise ValueError(f"{rel}: {exc}") from exc
            skipped.append((str(rel), str(exc)))
    for slug, (train, held, _) in pools.items():
        st = states[slug]
        if not train or not st.get("controlPlan26"):
            raise ValueError("missing district or control "+slug)
        panel26.restore_plan(dict(st, catalog=train, validation=held), 0)
    return pools, skipped


def schedule(slug, catalog, turn, focus, weights=None):
    """Keep paired jobs, four-mode rotation, focus, default and defense slots."""
    groups = defaultdict(lambda: defaultdict(list))
    for bid, row in sorted(catalog.items()):
        if not row["default"]:
            groups[row["source"]][row["family"]].append(bid)
    available = {k: (weights or {}).get(k, 1) for k in groups}
    if not available or min(available.values()) < 0 or not sum(available.values()):
        raise ValueError("no eligible category")
    # Obtain mode/style slots from the unchanged R26 planner, even for small pools.
    slots = {str(i): dict(default=i == 6) for i in range(7)}
    plan = raid22.schedule(slug, slots, turn, focus)
    rng = random.Random(f"hof/{slug}/{turn//4}")
    used, chosen = set(), []
    for _ in range(6):
        category = rng.choices(list(available), list(available.values()))[0]
        families = groups[category]
        options = sorted(set(families) - used)
        if not options:
            used.difference_update(families)
            options = sorted(families)
        family = rng.choice(options)
        used.add(family)
        chosen.append(rng.choice(families[family]))
    chosen.append(rng.choice(sorted(k for k,v in catalog.items() if v["default"])))
    return [(bid, *slot[1:]) for bid, slot in zip(chosen, plan)] + plan[7:]


if __name__ == "__main__":
    import sys
    pools, skipped = stage(sys.argv[1], read(Path(sys.argv[2]))["results"])
    for slug, (train, held, _) in pools.items():
        print(slug, len(train), len(held), Counter(r["source"] for r in train.values()))
    print("skipped", skipped)


WEIGHTS = {"internet": 60, "tournament": 30, "other": 10}


def balanced(slug, catalog, turn, focus):
    rows = {k: dict(v, source=v["source"] if v["source"] in WEIGHTS else "other")
            for k, v in catalog.items()}
    return schedule(slug, rows, turn, focus, WEIGHTS)


def telemetry(info, snapshot_id):
    # source and family already describe the rollout and attack mix.
    return dict(name=info["name"], default=info["default"], hof=snapshot_id,
                layoutFamily=info.get("family"), layoutSource=info.get("source"),
                difficulty=info.get("difficulty"))
