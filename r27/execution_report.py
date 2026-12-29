"""Summarize an A–E audit. Use within-wave gaps, not differences of medians."""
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
    for mode in "ABCDE":
        part = [r for r in rows if r["mode"]==mode]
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
        data["lastCommand"] = describe([w["lastCommandTick"]*.016 if w["lastCommandTick"] is not None
                                        else None for w in waves])
        out[mode] = data
    return out


if __name__=="__main__":
    print(json.dumps(summary(json.loads(Path(sys.argv[1]).read_text())["data"]),indent=2))
