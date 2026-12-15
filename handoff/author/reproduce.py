#!/usr/bin/env python3
"""python3 reproduce.py /path/to/clash-battle-engine  -  replay one Capital attack on libg."""
import json
import math
import os
import platform
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
if len(sys.argv) != 2:
    sys.exit(__doc__)
ENGINE = Path(sys.argv[1]).resolve()
sys.dont_write_bytecode = True
sys.path[:0] = [str(ENGINE / "tools/village-viewer"), str(ENGINE / "tools/clash-replay")]
import serve  # noqa: E402
from composition_library import local_catalogues  # noqa: E402


class NoPortraits:
    def composition_images(self, *args):
        return {}


board = json.loads((HERE / "board.json").read_text())
attack = json.loads((HERE / "attack.json").read_text())
library = local_catalogues(NoPortraits())["capital"]
cards = {key.split(":", 1)[-1].removeprefix("Capital "): (key, max(entry["levels"]))
         for group in ("units", "spells") for key, entry in library[group].items()}
orders = [dict(type=cards[o["card"]][0], x=o["x"], y=o["y"], at=o["at"]) for o in attack["orders"]]
army = [dict(type=cards[name][0], level=cards[name][1], count=count)
        for name, count in Counter(o["card"] for o in attack["orders"]).items()]

# The bridge takes whole tiles only, the native command is in 1/512 tile: patch the exact points in.
compile_whole = serve.native_trial.compile_orders


def compile_exact(request, library, database, size, margin, end):
    whole = [{**o, "x": math.floor(o["x"] + 0.5), "y": math.floor(o["y"] + 0.5)} for o in request["orders"]]
    avatar, commands = compile_whole({**request, "orders": whole}, library, database, size, margin, end)
    for order, command in zip([o for o in request["orders"] if o["at"] <= end], commands, strict=True):
        command["c"].update({axis: round((order[axis] + margin + 0.5) * 512) for axis in ("x", "y")})
    return avatar, commands


serve.native_trial.compile_orders = compile_exact


class Seeded:
    def __init__(self, pool):
        self.pool, self.visual_samples = pool, pool.visual_samples

    def run(self, document, *args, **kwargs):  # the bridge hard-codes timestamp 1284
        return self.pool.run({**document, "timestamp": attack["seed"]}, *args, **kwargs)


if platform.system() == "Linux":
    runtime = os.environ.get("CLASH_TRIAL_RUNTIME", ENGINE / ".tools/game-runtime/android-api34-x86_64.tar")
    command = serve.linux_worker_command(archive=Path(runtime) if Path(runtime).is_file() else None,
                                         bundle=serve.PREPARED_BUNDLE)
    pool_context = serve.ReplayPool(1, worker_command=command)
else:  # ADB path, not tested by us
    pool_context = serve.ReplayPool(1)

with pool_context as pool:
    def simulate(start):  # one 480-tick window of the same deterministic battle
        return serve.native_trial.simulate(
            Seeded(pool), {**board, "army": army, "orders": orders, "from": start, "until": min(start + 480, 3600)},
            serve.village_editor.catalogue()[0], {"capital": library}, serve.DATABASE, serve.TEMPLATE)

    # rejected drops are only reported for orders inside the requested window
    rejected, covered = set(), -1
    for order in orders:
        if order["at"] > covered:
            start = min(order["at"], 3598)
            rejected.update(simulate(start)["rejected"])
            covered = start + 440
    final = simulate(3599 - 480)

got = dict(stars=final["score"]["stars"], percent=final["score"]["percent"], rejected=len(rejected))
print("expected", attack["expected"])
print("got     ", got, "| attackers alive at the end:", sum(u[7] == 0 and u[4] > 0 for u in final["frames"][-1][2]))
sys.exit(got != attack["expected"])
