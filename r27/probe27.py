"""Matched counterfactuals. Never return a partial trajectory as a score."""
from collections import Counter
from rl import timing, seeds27


class Unavailable(Exception):
    pass


class Script:
    def __init__(self, record, mode, repeat=0, fresh=False):
        if mode not in ("A","B","C","D","E","F"):
            raise ValueError(mode)
        self.mode = mode
        self.fixed = mode in "BCE"
        self.order = mode in "CDEF"
        self.xy = mode in "DE"
        self.record = record
        self.repeat = repeat
        self.seed = seeds27.derive(record["seed"], "new") if fresh else record["seed"]
        self.seeds = seeds27.pair(self.seed) if fresh else seeds27.read(record)
        self.flags = []
        self.completed = []
        self.fresh = fresh

    def wave(self, phase):
        if phase >= len(self.record["trace"]):
            raise Unavailable("no second human army")
        w = self.record["trace"][phase]
        self.commands = w["commands"]
        return w

    def align(self, b):
        i = len(b.sent)
        if i >= len(self.commands):
            if self.mode=="F":
                return True  # Free tail after a winning prefix with reserves.
            if self.fixed or self.order:
                self.flags.append("schedule exhausted")
                return False
        elif self.fixed and b.tick > self.commands[i][0]:
            raise Unavailable(f"missed tick {self.commands[i][0]} at {b.tick}")
        return True

    def mask(self, b, legal, names):
        if self.order and len(b.sent) < len(self.commands):
            c = names.index(self.commands[len(b.sent)][1])
            if not legal[c]:
                raise Unavailable(f"unavailable card {names[c]} at {b.tick}")
            legal = legal.copy()
            legal[:] = False
            legal[c] = True
        return legal

    def action(self, b, x, spell, action):
        i = len(b.sent)
        c, pos, dx, dy, w, pause = action
        if self.fixed:
            if self.commands[i][0] > b.end - sum(b.inventory.values()):
                raise Unavailable("outside remaining deployment window")
            gap = self.commands[i][0] - b.tick
            if gap:
                return [c,0,0,0,timing.bin_for(gap,True),1]
            pause = 0
            gap = self.commands[i+1][0]-b.tick-1 if i+1 < len(self.commands) else 0
            w = timing.bin_for(gap,False)
        if not pause and self.xy:
            _,card,a,z = self.commands[i]
            u, y = int(a+.5), int(z+.5)
            if not spell[c] and not x[0,y,u]:
                raise Unavailable(f"closed cell {card} {u},{y} at {b.tick}")
            pos, dx, dy = y*50+u, round((a-u)*512)+256, round((z-y)*512)+256
        return [c,pos,dx,dy,w,pause]

    def finish(self, wave):
        if self.mode == "F":
            used = [row[1] for row in wave["commands"]]
            expected = [row[1] for row in self.commands]
            n = min(len(used),len(expected))
            if used[:n] != expected[:n]:
                raise ValueError("Forced card prefix diverged")
            wave["timing26"]["freeTail"] = len(used) - n
        self.completed.append(wave)
        if self.flags[-1:] == ["schedule exhausted"] and wave["result"]["percent"] == 100:
            self.flags.pop()
        if len(wave["commands"]) < len(self.commands):
            self.flags.append("early end" if wave["result"]["percent"]==100 else "incomplete")
        if self.mode=="E" and not self.fresh:
            source = self.record["trace"][len(self.completed)-1]
            if wave["commands"] != source["commands"] or wave["result"] != source["result"]:
                raise ValueError(("human trace mismatch", self.record["name"]))

    def check_label(self, b, can_wait, pause):
        if self.fixed and pause and not can_wait:
            raise Unavailable(f"no wait available at {b.tick}")

    def summary(self):
        waves = self.completed
        out = dict(name=self.record["name"], mode=self.mode, repeat=self.repeat, fresh=self.fresh,
                   seed=self.seed, waveSeeds=self.seeds, flags=self.flags,
                   timing=[w["timing26"] for w in waves],
                   refusals=sum(len(w["refusals"]) for w in waves))
        cards = Counter(o["card"] for w in self.record["trace"] for o in w["recipe"]["orders"])
        out["family"] = "golem" if cards["Mountain Golem"] else "sparky" if cards["Mega Sparky"] else "mass"
        if waves and (not self.flags or waves[-1]["result"]["percent"]==100):
            out["score"] = [waves[-1]["result"][k] for k in ("stars","percent")]
        return out


def rollout(script, select, play, spells):
    r = script.record
    select(r["slug"])
    preset = [sorted((o["card"] for o in w["recipe"]["orders"]),key=lambda c:(c in spells,c))
              for w in r["trace"]]
    return play((script.seed,r["layout"],"open","archive",preset),script=script)


def audit(records, select, play, spells, repeats, fresh):
    rows = []
    for r in records:
        for mode in "EABCDF":
            for i in range(1 if mode=="E" else repeats):
                script = Script(r,mode,i,fresh)
                try:
                    rollout(script,select,play,spells)
                except Unavailable as exc:
                    if mode=="E" and not fresh:
                        raise
                    script.flags.append(str(exc))
                result = script.summary()
                rows.append(result)
                print(r["name"], mode, i, result.get("score"), result["flags"], flush=True)
    return rows


def validation(select, play, replay, pools, modes, repeats):
    """Unused boards, common fresh seed pairs and independent policy streams."""
    rows = []
    for slug in sorted(pools):
        _, _, _, held = select(slug)
        for bid, board in sorted(held.items()):
            for mode in modes:
                for i in range(repeats):
                    seed = seeds27.derive(i, f"validation/{slug}/{bid}/{mode}")
                    score,_,rejected,rec = play((seed,board,mode,"policy",None))
                    if score[0] == 3 and not replay(board,rec):
                        raise ValueError("Invalid validation clear")
                    rows.append(dict(district=slug,board=bid,mode=mode,repeat=i,
                                     seed=seed,waveSeeds=rec["waveSeeds"],policySeed=rec["policySeed"],
                                     stars=score[0],pct=score[1],rejected=rejected,
                                     timing=[w["timing26"] for w in rec["trace"]],
                                     cards=[[o["card"] for o in w["recipe"]["orders"]] for w in rec["trace"]]))
        print("Validation",slug,len(rows),flush=True)
    return rows
