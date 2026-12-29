"""Summarize an A–F audit. Use within-wave gaps, not differences of medians."""
from collections import Counter
import json
from pathlib import Path
from statistics import mean, median
import sys


def describe(values):
    sample = [v for v in values if v is not None]
    return dict(n=len(sample), missing=len(values)-len(sample),
                median=round(median(sample),3) if sample else None)


def summary(rows):
    out = {}
    for mode in "ABCDEF":
        part = [r for r in rows if r["mode"]==mode]
        if not part:
            continue
        valid = [r for r in part if "score" in r]
        waves = [w for r in valid for w in r["timing"]]
        data = dict(attempts=len(part),complete=len(valid),
                    flags=Counter(flag.split()[0] for r in part for flag in r["flags"]),
                    meanPct=round(mean(r["score"][1] for r in valid),3) if valid else None)
        for category in ("troops","spellCapacity"):
            quarters = []
            for w in waves:
                # The first pilot wrote spell capacity to the old spell timeline key.
                obj = w.get(category,w.get("spells"))
                if not isinstance(obj,dict):
                    raise ValueError("Missing capacity")
                quarters.append([None if t is None else .016*t for t in obj["quartileTicks"]])
            data[category] = dict(quartiles=[describe([q[i] for q in quarters]) for i in range(4)],
                                  halfToLast=describe([q[3]-q[1] if q[3] is not None else None for q in quarters]))
        for name in ("Mountain Golem","Mega Sparky"):
            pairs = [(t,w["last"]) for w in waves for c,t in w["core"] if c==name]
            data[name] = dict(deploy=describe([a for a,_ in pairs]),last=sum(a==b for a,b in pairs),
                              untilLastTroop=describe([b-a for a,b in pairs]))
            reserves = [left for w in waves for c,t,left in w.get("coreReserve",[]) if c==name]
            data[name]["remainingHousing"] = describe(reserves)
        if mode=="F":
            if any(type(w.get("freeTail")) is not int or w["freeTail"]<0 for w in waves):
                raise ValueError("Invalid free tail count")
            data["freeTailCommands"] = sum(w["freeTail"] for w in waves)
            data["freeTailRaids"] = sum(any(w["freeTail"] for w in r["timing"]) for r in valid)
            def key(r):
                return r["name"],r["repeat"],r["seed"],tuple(r["waveSeeds"]),r["fresh"]
            baseline = {key(r):r["score"][1] for r in rows if r["mode"]=="A" and "score" in r}
            for mode_name in ("A","F"):
                keys = [key(r) for r in rows if r["mode"]==mode_name]
                if len(set(keys))!=len(keys):
                    raise ValueError("Duplicate audit sample")
                if mode_name=="A":
                    original = set(keys)
                elif set(keys)!=original:
                    raise ValueError("Missing matched audit sample")
            paired = [r for r in valid if key(r) in baseline]
            for label, subset in (("matched",paired),
                                  ("golem",[r for r in paired if r["family"]=="golem"]),
                                  ("sparky",[r for r in paired if r["family"]=="sparky"]),
                                  ("noTail",[r for r in paired
                                    if not any(w["freeTail"] for w in r["timing"])])):
                diffs = [r["score"][1]-baseline[key(r)] for r in subset]
                data[label] = dict(n=len(diffs),better=sum(d>0 for d in diffs),
                                   worse=sum(d<0 for d in diffs),same=diffs.count(0),
                                   meanDelta=round(mean(diffs),3) if diffs else None)
        data["lastCommand"] = describe([w["lastCommandTick"]*.016 if w["lastCommandTick"] is not None
                                        else None for w in waves])
        out[mode] = data
    return out


if __name__=="__main__":
    print(json.dumps(summary(json.loads(Path(sys.argv[1]).read_text())["data"]),indent=2))
