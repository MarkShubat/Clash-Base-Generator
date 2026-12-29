"""Freeze a new private sample from a synced inbox. No automatic pool changes."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path


def freeze(folder, dest):
    files = sorted(folder.glob("raid_*.json"))
    if not files or dest.exists():
        raise ValueError("Expected a populated inbox and a new output filename")
    # Validate before opening the destination, keep original bytes for legacy records.
    records = {}
    for p in files:
        raw = p.read_bytes()
        r = json.loads(raw)
        if (r.get("format") != "E7.2-human" or r.get("complete") is not True
                or r.get("replayVerified") is not True or r.get("source")!="human"
                or ("raidId" in r and p.stem!="raid_"+r["raidId"])):
            raise ValueError(p.name)
        records[p.name] = raw
    with zipfile.ZipFile(dest,"x") as out:
        for name, raw in records.items():
            out.writestr(zipfile.ZipInfo("verified/"+name),raw,compress_type=zipfile.ZIP_DEFLATED)
    print(len(files), hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    freeze(Path(sys.argv[1]),Path(sys.argv[2]))
