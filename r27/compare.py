"""Strict paired summary. Holdout outcomes and on-policy exploration stay separate."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median


def read(path):
    return json.loads(path.read_text())


def score(rows):
    return dict(n=len(rows), triples=sum(x["stars"]==3 for x in rows),
                twoPlus=sum(x["stars"]>=2 for x in rows),
                pct=round(mean(x["pct"] for x in rows),3) if rows else None,
                rejected=sum(x["rejected"] for x in rows))


def summarize_training(path, trial):
    perf = read(path/"perf.json")
    metrics = read(path/"metrics.json")
    if perf["trial27"]!=trial or metrics["episodes"]!=perf["end"]:
        raise ValueError("Incomplete training snapshot")
    rows = [r for p in path.glob("*/pairs.json") for r in read(p)
            if trial["start"] <= r["step"]*16 < perf["end"]]
    by_sample = {r["sampleSeed"]:r for r in rows}
    if len(by_sample)!=len(rows) or len(rows)!=min(trial["episodes"],1024*8):
        raise ValueError("Training sample mismatch")
    for r in rows:
        other = by_sample[r["sampleSeed"]^1]
        if (any(r[k]!=other[k] for k in ("board","mode","style","waveSeeds","taskSeed","finishOnly"))
            or r["policySeed"]==other["policySeed"]):
            raise ValueError("Alternative mismatched")
    diagnostics = sorted((d for s in metrics["results"].values() for d in s["diagnostics"]),key=lambda d:d["at"])
    if trial["arm"].endswith("demo") and diagnostics[-1]["imitation27"]["weight"]!=0:
        raise ValueError("No post-imitation evaluation")
    stats = defaultdict(Counter)
    timings = defaultdict(list)
    for r in rows:
        if r["source"]!="human" or r["finishOnly"] or r["default"]:
            continue
        group = "free" if r["style"]=="policy" else "assigned"
        cards = sum(r["cards"],[])
        for label in (group,group+"/"+r["style"],group+"/mode/"+r["mode"]):
            s = stats[label]
            s["n"]+=1
            s["triples"]+=int(r["score"][0]==3)
            s["verified"]+=int(r.get("verified") is True)
            s["golem"]+=int("Mountain Golem" in cards)
            s["sparky"]+=int("Mega Sparky" in cards)
            s["miners"]+=int("Super Miner" in cards)
            s["rejected"]+=r["rejected"]
        for w in r["waves"]:
            t = w["timing"]["lastCommandTick"]
            if t is not None:
                timings[group].append(t*.016)
    return dict(trainingRows=len(rows), groups=stats,
                clock={k:dict(waves=len(v),median=round(median(v),2),after60=sum(t>60 for t in v)) for k,v in timings.items()},
                imitation=[d["imitation27"] for d in diagnostics if "imitation27" in d],
                transfer={k:perf[k] for k in ("acceptedDemos","specialReplays","rehearsals","replayStyles")},
                episodesPerHour=round((perf["end"]-perf["start"])*3600/perf["elapsed"]),
                fullSession=perf["start"]==trial["start"])


def same_pilot(original, rerun):
    # Early pilots lack core reserve or a separate spell timeline. Compare every
    # recorded field including capacity, leaving both input files intact.
    import copy
    if len(original)!=len(rerun):
        return False
    normalized = copy.deepcopy(rerun)
    for a,b in zip(original,normalized):
        for previous,current in zip(a["timing"],b["timing"]):
            if "coreReserve" not in previous:
                current.pop("coreReserve",None)
            if isinstance(previous.get("spells"),dict) and "spellCapacity" in current:
                current["spells"] = current.pop("spellCapacity")
    return original==normalized


def compare(root, repeats=1, confirm=False):
    common = read(root/"comparison.json")
    end = common["start"]+common["episodes"]
    tables, result = {}, {}
    arms = ["baseline","timing","demo"]
    contrasts = [("baseline","timing"),("baseline","demo"),("timing","demo")]
    if (root/"R27_baseline_demo").exists():
        arms.append("baseline_demo")
        contrasts.extend([("baseline","baseline_demo"),("baseline_demo","demo")])
    if confirm:
        if repeats<=1:
            raise ValueError("Need repeats beyond the pilot")
        arms = ["baseline","baseline_demo"]
        contrasts = [tuple(arms)]
    schedule = None
    for arm in arms:
        path = root/("R27_"+arm)
        trial = dict(common,arm=arm)
        evaluation = read(path/f"validation-{end}-{repeats}.json")
        if evaluation["at"]!=end or evaluation["trial"]!=trial:
            raise ValueError("Unmatched validation")
        rows = evaluation["data"]
        table = {(r["district"],r["board"],r["mode"],r["repeat"],*r["waveSeeds"],r["policySeed"]):r for r in rows}
        if (len(table)!=len(rows) or len(rows)!=8*4*repeats or
            len({(k[0],k[2],k[3]) for k in table})!=len(table)):
            raise ValueError("Duplicate or missing validation slot")
        if confirm:
            pilot = read(path/f"validation-{end}-1.json")
            if pilot["trial"]!=trial or not same_pilot(pilot["data"],[r for r in rows if r["repeat"]==0]):
                raise ValueError("The first seed did not reproduce")
            rows = [r for r in rows if r["repeat"]>0]
            table = {k:v for k,v in table.items() if v["repeat"]>0}
        plan = sorted((r["sampleSeed"],r["taskSeed"],r["policySeed"],r["waveSeeds"],
                       r["mode"],r["style"],r["board"],r["source"],r["hof"])
                      for data in path.glob("*/pairs.json") for r in read(data))
        if schedule is not None and schedule!=plan:
            raise ValueError("Training assignments changed")
        schedule = plan
        tables[arm] = table
        result[arm] = dict(validation=score(rows),byMode={m:score([r for r in rows if r["mode"]==m])
                              for m in ("open","cap5","cap3","cap0")},**summarize_training(path,trial))
    for left,right in contrasts:
        a,b = tables[left],tables[right]
        if a.keys()!=b.keys():
            raise ValueError("Validation seed/board mismatch")
        delta = [b[k]["pct"]-a[k]["pct"] for k in a]
        result[left+"->"+right] = dict(n=len(a),gained=sum(a[k]["stars"]<3==b[k]["stars"] for k in a),
            lost=sum(b[k]["stars"]<3==a[k]["stars"] for k in a),meanDelta=round(mean(delta),3),
            improved=sum(d>0 for d in delta),equal=delta.count(0),worse=sum(d<0 for d in delta),
            byDistrict={slug:round(mean(b[k]["pct"]-a[k]["pct"] for k in a if k[0]==slug),3)
                        for slug in sorted({k[0] for k in a})})
    return result


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("repeats",type=int,nargs="?",default=1)
    parser.add_argument("--confirm",action="store_true")
    args=parser.parse_args()
    print(json.dumps(compare(args.root,args.repeats,args.confirm),indent=2))
