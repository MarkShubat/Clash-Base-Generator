"""Private E7.2-human data. Never turn replays into on-policy rollouts."""
import hashlib
import json
import zipfile
from pathlib import Path
from rl import seeds27

LEGACY = "0a54771c88f99dc6f0f1ce306ac701f80a84b456d1842326f39ce996166d9fc4"
EXPECTED = {"balloon_lagoon_default": [100], "barbarian_camp_internet_01": [44, 100],
            "dragon_cliffs_internet_01": [65, 100], "dragon_cliffs_internet_02": [39, 75],
            "golem_quarry_internet_04": [43, 100]}


def identify(layout, pools):
    from rl import terrain as t
    slug = next(s for s, v in t.IDS.items() if v == layout["board"]["id"])
    train, held, docs = pools[slug]
    if not t.valid(slug, layout):
        raise ValueError("Invalid layout")
    def shape(doc):
        return sorted((o["key"], o["x"], o["y"]) for o in t.items(doc)
                      if t.CAT[o["key"]]["kind"] != "trap")
    key = t.ident(layout)
    shape0 = shape(layout)
    matches = [b for b, doc in docs.items() if shape(doc) == shape0]
    if any(b in held for b in matches) or key in held:
        raise ValueError("Held out geometry")
    if key not in train:
        if len(matches) != 1:
            raise ValueError("Unknown or ambiguous geometry")
        key = matches[0]
    if train[key]["family"] in {r["family"] for s in pools.values() for r in s[1].values()}:
        raise ValueError("Held out family")
    return slug, train[key]


def load(filename, pools):
    seen = {}
    records = []
    with zipfile.ZipFile(filename) as z:
        for entry in sorted(z.infolist(), key=lambda f: f.filename):
            path = Path(entry.filename)
            if path.parent.name != "verified" or path.suffix != ".json":
                continue
            raw = z.read(entry)
            r = json.loads(raw)
            if not (r.get("complete") is True and r.get("replayVerified") is True
                    and r.get("format") == "E7.2-human" and r.get("source") == "human"
                    and r.get("tickMs") == 16 and r.get("guardSchema") == 2):
                continue
            trace = r["trace"]
            if not trace:
                raise ValueError("Empty trace")
            final = trace[-1]["result"]
            if (len(trace) not in (1, 2) or (len(trace) == 1) != (trace[0]["result"]["percent"] == 100)
                    or r["score"][:2] != [final["stars"], final["percent"]]):
                raise ValueError("Inconsistent completion")
            slug, meta = identify(r["layout"], pools)
            ref = r.get("collection", {})
            if (ref.get("split", "train") not in ("train", "inbox")
                    or ref.get("family", meta["family"]) != meta["family"]
                    or ref.get("id", meta["name"]) != meta["name"]):
                raise ValueError("Wrong collection binding")
            seeds = seeds27.read(r)
            sources = r.get("armySources", [])
            legacy = hashlib.sha256(raw).hexdigest() == LEGACY and meta["name"] == "balloon_lagoon_default"
            allowed = (legacy or (len(sources) == len(trace) and all(s in ("manual", "recipe") for s in sources)))
            eligible = allowed and not r.get("excludeFromTraining") and final["stars"] == 3
            from rl.terrain import ident
            key = json.dumps([ident(r["layout"]), seeds, [w["commands"] for w in trace]])
            if key in seen:
                if seen[key]!=r:
                    raise ValueError("Conflicting labels for the same raid")
                continue
            seen[key]=r
            records.append(dict(r, slug=slug, name=meta["name"], eligible=eligible, legacy=legacy))
    return records


def verify(engine, records, fixture=False):
    from rl.engine import Drop
    from rl.waves import valid_route
    import army
    cfg = army.load()
    totals = [0, 0, 0]
    results = {}
    for r in records:
        cards = [[o["card"] for o in w["recipe"]["orders"]] for w in r["trace"]]
        if (not valid_route(cards) or any(army.spaces(w["recipe"],cfg) !=
             (cfg["troop_spaces"],cfg["spell_spaces"]) for w in r["trace"])):
            r["eligible"] = False
            r["diagnosticOnly"] = "army not representable"
        state = None
        for seed, w in zip(seeds27.read(r), r["trace"]):
            if w["recipe"]["district"]!=r["layout"]["board"]["id"]:
                raise ValueError("Different layout and recipe districts")
            with engine.session(r["layout"], w["recipe"], seed, state) as b:
                b.worker.delta = True
                if b.pending:
                    b.step(len(b.pending), borrow=True)
                for tick, card, x, y in w["commands"]:
                    if b.tick < tick:
                        b.step(tick, borrow=True)
                    if b.done or tick != b.tick or b.try_drop(Drop(card, x, y)) is None:
                        raise ValueError((r["name"], tick, card))
                if not b.done:
                    b.step(b.end, borrow=True)
                state = b.result()
                for k, v in state.items():
                    if w["result"][k] != v:
                        raise ValueError((r["name"], k))
                if sum(b.inventory.values()) != w["unused"]:
                    raise ValueError("Inventory mismatch")
                totals[0] += 1
                totals[1] += len(b.sent)
                totals[2] += len(w.get("refusals", []))
        results[r["name"]] = [w["result"]["percent"] for w in r["trace"]]
    if fixture and (results != EXPECTED or totals != [9, 146, 13] or sum(r["eligible"] for r in records) != 4):
        raise ValueError((results, totals))
    return dict(results=results, waves=totals[0], accepted=totals[1], excluded=totals[2])
