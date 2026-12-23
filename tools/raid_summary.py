"""Read a local R15 snapshot without loading checkpoints."""
import argparse
from collections import defaultdict
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def stats(rows):
    n = len(rows)
    if not n:
        return "—"
    wins = [r for r in rows if r["score"][0] == 3]
    verified = sum(r.get("verified") is True for r in wins)
    avg = sum(r["score"][1] for r in rows) / n
    return f"{verified}/{n} ({verified/n:.1%}) raw={len(wins)} avg={avg:.1f}%"


def summary(run, window=200):
    if window < 1:
        raise ValueError("window must be positive")
    m = read(run / "metrics.json")
    if m["version"] != 15:
        raise ValueError("Expected R15")
    end, start = m["episodes"], m["r15Origin"]
    out = [f"R15 episodes={end} (+{end-start}) objective={m['objective']}",
           f"human non-default policy | verified 3★/N | last {window} vs previous | usage S/F/H1"]
    for district in m["active"]:
        path = run / district / "pairs.json"
        if not path.exists():
            out.append(f"{district}: missing pairs.json")
            continue
        groups = defaultdict(list)
        future = 0
        for row in read(path):
            step = row["step"] * 16
            if step >= end:
                future += 1
            elif step >= start and row["source"] == "human" and row["style"] == "policy" and not row["default"]:
                groups[row["mode"]].append(row)
        if future:
            out.append(f"{district}: skipped {future} beyond snapshot")
        if not groups:
            out.append(f"{district}: no eligible pairs")
        for mode, rows in sorted(groups.items()):
            current = rows[-window:]
            usage = []
            for key in ("sparky", "freeze", "haste"):
                values = [r.get("events", {}).get(key) for r in current]
                count = sum("1" in str(v) if key == "haste" else v != "0" for v in values)
                usage.append("?" if None in values else f"{count/len(values):.0%}")
            out.append(f"{district} {mode} {stats(current)} vs {stats(rows[-2*window:-window])} {'/'.join(usage)}")
    return "\n".join(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--window", type=int, default=200)
    args = parser.parse_args()
    print(summary(args.run, args.window))
