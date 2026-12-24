"""Capital replay adapter. All external step targets are absolute native ticks."""
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
import sys


@dataclass(frozen=True)
class Drop:
    card: str
    x: float
    y: float


def at(command):
    return command["c"]["base"]["t"]


def position(command, drop, margin, size):
    cmd = deepcopy(command)
    for axis in ("x", "y"):
        value = getattr(drop, axis)
        if not isfinite(value) or not 0 <= value + .5 < size:
            raise ValueError(f"invalid {axis}: {value}")
        coordinate = round((value + .5) * 512)
        if coordinate >= size * 512:
            raise ValueError("rounded coordinate outside board")
        cmd["c"][axis] = coordinate + margin * 512
    return cmd


class CapitalEngine:
    """One shared worker pool. Each session exclusively leases one worker."""

    def __init__(self, serve, pool, library, *, interval=False):
        self.interval = interval
        sim = str(Path(__file__).resolve().parents[2] / "sim")
        if sim not in sys.path:
            sys.path.insert(0, sim)
        import two_attacks
        import zone

        self.rules, self.zone = two_attacks, zone
        self.serve, self.pool, self.library = serve, pool, library
        self.cat = serve.village_editor.catalogue()[0]
        self.cards = two_attacks.attack.resolve_cards(library)
        self.end = serve.native_trial.native_tick(two_attacks.attack.LAST)

    @contextmanager
    def session(self, base, recipe, seed, state=None):
        """Recipe supplies inventory and an optional reference schedule, never autoplay."""
        t, serve = self.rules, self.serve
        native = serve.native_trial
        req = t.attack.request_for(t.layout.engine_board(base), recipe, self.cards, quiet=True)
        if state is not None:
            req.update(remaining=list(state["remaining"]), carry=deepcopy(state["carry"]))
        level, placed, size, margin = native.layout(req, self.cat, serve.DATABASE)
        # Compile integer cells without monkey-patching the shared native module.
        whole = dict(req)
        for field in ("carry", "orders"):
            whole[field] = [dict(o, x=t.attack.cell(o["x"]), y=t.attack.cell(o["y"]))
                            for o in req.get(field, [])]
        avatar, commands = native.compile_orders(whole, self.library, serve.DATABASE,
                                                 size, margin, t.attack.LAST)
        carry = req.get("carry", [])
        drops = [Drop(o["card"], o["x"], o["y"]) for o in recipe["orders"]]
        coords = [Drop("", o["x"], o["y"]) for o in carry] + drops
        commands = [position(c, d, margin, size) for c, d in zip(commands, coords, strict=True)]
        doc = dict(level=level, defender={}, attacker=avatar, globals=native.globals_for(serve.TEMPLATE),
                   calendar=dict(events=[]), timestamp=seed, end_tick=self.end, cmd=[])
        native.resume_district(doc, req, placed, self.cat)
        with self.pool.session(doc) as worker:
            yield Battle(self, worker, req, placed, size, margin, commands, drops)


class Battle:
    def __init__(self, engine, worker, request, placed, size, margin, commands, drops):
        self.engine, self.worker = engine, worker
        self.request, self.placed = request, placed
        self.size, self.margin = size, margin
        self.end = engine.end
        n = len(request.get("carry", []))
        self.pending = deepcopy(commands[:n])
        self.schedule = tuple((at(c), d) for c, d in zip(commands[n:], drops, strict=True))
        self.templates = {d.card: c for c, d in zip(commands[n:], drops, strict=True)}
        self.inventory = Counter(d.card for d in drops)
        self.sent, self.spent = [], set()
        self.failed = False
        self._advance(0, [])

    def _advance(self, target, commands):
        profile = getattr(self.engine, 'profile', None)
        if profile is None:
            return self._advance_raw(target, commands)
        with profile.measure('engine_step'):
            return self._advance_raw(target, commands)

    def _advance_raw(self, target, commands):
        self.failed = True  # a protocol error can leave the native clock advanced
        # Batch capture_defenses samples every even native tick. A spent trap
        # can disappear before the next requested observation.
        start = getattr(self, "tick", 0)
        if getattr(self.engine, "interval", False):
            v = self.worker.live_step(target, commands, defenses=True, spells=not getattr(self.engine,"incremental",False),
                                      actor_visuals=True, spent=True, projectiles=hasattr(self,"observer"))
            # Internal state only. Never add the trap history to observations.
            self.spent.update(i - 503_000_000 for i in v.pop("spentTrapIds"))
        else:
            for sample in range(start + 2 - start % 2, target, 2):
                partial = self.worker.live_step(sample, commands, buildings=False, actors=False,
                                                actor_health=False, defenses=True)
                self._record(partial, commands, start)
                commands = []
                if partial["contextFinished"]:
                    target = partial["finalTick"]
                    break
            v = self.worker.live_step(target, commands, defenses=True, spells=True, actor_visuals=True)
        tick = v["frame"]["tick"]
        if tick > target or (tick != target and not v["contextFinished"]):
            raise RuntimeError(f"unexpected native tick {tick} for {target}")
        self._record(v, commands, tick)
        self.tick = tick
        self.done = v["contextFinished"] or tick == self.end
        self.snapshot = v
        self.hp = {self.placed[b["id"]][0]: b["hp"] for b in v["frame"]["buildings"]
                   if b["id"] in self.placed and b["hp"]}
        if hasattr(self,"observer"):self.observer.sample(self)
        self.failed = False

    def _record(self, v, commands, tick):
        if commands and v["commandApplied"] != [True] * len(commands) and not (getattr(self,"trying",False) and v["commandApplied"] == [False]):
            raise RuntimeError(f"command receipt at {tick}: {v['commandApplied']}")
        if v["pendingCommands"]:
            raise RuntimeError("unconsumed native commands")
        for sample, rows in v["defenseFrames"]:
            if sample % 2 == 0:
                self.spent.update(row[0] - 503_000_000 for row in rows if row[2])

    def observe(self):
        if self.failed:
            raise RuntimeError("invalid session")
        return deepcopy(self.snapshot)

    def reachable(self):
        board = self.request["board"]
        dead = set(range(len(board["items"]))) - self.hp.keys()
        mode = getattr(self.engine, 'zone_cache', 'off')
        hit = mode != 'off' and getattr(self, '_dead', None) == dead
        if hit and mode == 'on':
            return self._zone
        result = self.engine.zone.reachable(self.engine.cat, board, dead)
        if hit and result != self._zone:
            raise RuntimeError('zone mismatch')
        if mode != 'off':
            self._dead, self._zone = dead, result
        return result

    def step(self, until_tick, commands=(), *, borrow=False):
        """Carry first, then one drop per tick. Treat borrowed snapshots as read-only."""
        if self.failed or self.done or type(until_tick) is not int or not self.tick < until_tick <= self.end:
            raise ValueError("invalid step or closed battle")
        drops = tuple(commands)
        if len(self.pending) + len(drops) > until_tick - self.tick:
            raise ValueError("allow one native tick per command including carry")
        if Counter(d.card for d in drops) - self.inventory:
            raise ValueError("card unavailable")
        prepared = [position(self.templates[d.card], d, self.margin, self.size) for d in drops]
        queue = [(c, None) for c in self.pending] + list(zip(prepared, drops))
        self.pending = []
        for i, (cmd, drop) in enumerate(queue):
            now = self.tick
            cmd["c"]["base"]["t"] = now
            self._advance(now + 1 if i + 1 < len(queue) else until_tick, [cmd])
            if drop is not None:
                self.inventory[drop.card] -= 1
                self.sent.append((now, drop))
            if self.done:
                break
        if not queue:
            self._advance(until_tick, [])
        return self.snapshot if borrow else self.observe()

    def try_drop(self, drop):
        if self.failed or self.done or self.pending or self.inventory[drop.card]<=0:
            raise ValueError('invalid drop')
        cmd=position(self.templates[drop.card],drop,self.margin,self.size)
        now=self.tick
        cmd['c']['base']['t']=now
        self.trying=True
        try:
            self._advance(now+1,[cmd])
        finally:
            self.trying=False
        if self.snapshot['commandApplied']==[False]:
            return None
        self.inventory[drop.card]-=1
        self.sent.append((now,drop))
        return self.snapshot

    def result(self):
        if self.failed or not self.done:
            raise RuntimeError("battle has no result")
        e, v = self.engine, self.snapshot
        palette = e.cat["modes"]["capital"]
        items = self.request["board"]["items"]
        before = self.request.get("remaining")
        remaining = e.rules.district_remaining(palette, items, self.hp, self.spent, before)
        score = (v["stars"], v["destruction"]) if before is None else (
            e.rules.district_score(palette, items, remaining))
        orders = [dict(card=d.card, x=d.x, y=d.y, at=tick * 16 // 50) for tick, d in self.sent if tick < self.end]
        carry = e.rules.carried_spells({"orders": orders}, e.cards, e.library)
        return dict(stars=score[0], percent=score[1], remaining=remaining, carry=carry,
                    tick=self.tick, context_finished=v["contextFinished"],
                    score_finalized=v["scoreFinalized"])
