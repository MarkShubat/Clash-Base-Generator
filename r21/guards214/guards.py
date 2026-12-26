"""Persistent Capital garrisons. The build pins actor types, spawn ticks and coordinates."""

POSTS = {
    "Super Giant Post": (76000005, (4, 68)),
    "Siege Cart Post": (76000020, (4,)),
    "Super Dragon Post": (76000035, (4,)),
}


def slots(items):
    for index, item in enumerate(items):
        if item["key"] in POSTS:
            kind, ticks = POSTS[item["key"]]
            for tick in ticks:
                yield dict(
                    id=500000000 + index,
                    type=kind,
                    tick=tick,
                    x=item["x"] * 512,
                    y=item["y"] * 512 + 768,
                )


SPEAR = 76000033
SOURCES = {
    SPEAR: (63000062, 4),
    76000005: (63000066, 5),
    76000020: (63000071, 5),
    76000035: (63000076, 5),
}


def resume(doc, request, state, native, placed, catalogue):
    native.resume_district(doc, request, placed, catalogue)
    if state is None:
        return
    items = request["board"]["items"]
    expected = list(slots(items))
    guards = state.get("guards", [])
    if len(expected) != len(guards):
        raise ValueError("Missing guard history")
    request["_previous_guards"] = guards
    arrivals = request["_arrivals"] = {}
    restore = []

    def free(kind, level, hp, x, y):
        start, limit = SOURCES[kind]
        if not all(type(v) is int for v in (x, y, hp, level)) or not (
            0 <= x < 25600
            and 0 <= y < 25600
            and 1 <= level <= limit
            and 0 < hp <= 100000000
        ):
            raise ValueError("Invalid free defender")
        identity = 500003000 + len(restore)
        doc["level"]["buildings"].append(
            dict(id=identity, data=start + level - 1, x=x // 512, y=y // 512, lvl=0)
        )
        restore.append(dict(id=identity, hp=hp, type=kind, tick=4, x=x, y=y, remove=1))

    released = []
    for i, (slot, saved) in enumerate(zip(expected, guards, strict=True)):
        if any(saved[k] != v for k, v in slot.items()):
            raise ValueError("Guard mismatch")
        hp = saved["hp"]
        if hp is None and slot["tick"] == 68 and slot["id"] in placed:
            continue
        if type(hp) is not int or not 0 <= hp <= 100000000:
            raise ValueError("Invalid HP")
        if slot["id"] in placed:
            restore.append(dict(slot, hp=hp, remove=0))
        elif hp:
            item = items[slot["id"] - 500000000]
            x, y = saved.get("last", [slot["x"], slot["y"]])
            arrivals[i] = (4, x, y)
            released.append((slot["type"], item.get("level", 1), hp, x, y))
    for args in released:
        free(*args)
    guns = [500000000 + i for i, b in enumerate(items) if b["key"] == "Goblin Thrower"]
    if guns:
        ammo = state["throwers"]
        if [r["id"] for r in ammo] != [i for i in guns if i in placed] or any(
            type(r["ammo"]) is not int or not 0 <= r["ammo"] <= 5 for r in ammo
        ):
            raise ValueError("Invalid thrower history")
        doc["districtAmmo"] = ammo
        if len(state["goblins"]) > 15 * len(guns):
            raise ValueError("Too many survivors")
        for g in state["goblins"]:
            free(SPEAR, g["level"], g["hp"], g["x"], g["y"])
    if restore:
        doc["districtGuards"] = restore


class Garrison:
    def __init__(self, request):
        items = request["board"]["items"]
        self.slots = list(slots(items))
        self.guns = [i for i, b in enumerate(items) if b["key"] == "Goblin Thrower"]
        self.ammo = {}
        self.dead = {
            i for i, g in enumerate(request.get("_previous_guards", [])) if g["hp"] == 0
        }
        self.arrivals = request.get("_arrivals", {})
        self.boundaries = sorted({s["tick"] for s in self.slots})
        self.ids = {}

    def consume(self, frames):
        if not self.guns:
            return
        for _, rows in frames:
            for row in rows:
                if row[3] == -2:
                    self.ammo[row[0]] = row[4]
            rows[:] = [row for row in rows if row[3] != -2]

    def mines(self, frame, remaining):
        if not self.guns:
            return [], []
        guns = [
            dict(id=500000000 + i, ammo=self.ammo[500000000 + i])
            for i in self.guns
            if remaining[i]
        ]
        levels = {r[0]: r[2] for r in frame["actorVisualFrame"][1] if r[1] == 1}
        goblins = [
            dict(x=x, y=y, hp=hp, level=levels[uid])
            for uid, k, x, y, hp, _ in frame["actorFrame"][1]
            if k == SPEAR and uid in levels and hp > 0
        ]
        return guns, goblins

    def capture(self, tick, frame):
        if tick not in self.boundaries:
            return
        defenders = {r[0] for r in frame["actorVisualFrame"][1] if r[1] == 1}
        fresh = {}
        for uid, kind, x, y, *_ in frame["actorFrame"][1]:
            if uid in defenders and uid not in self.ids.values():
                fresh.setdefault((kind, x, y), []).append(uid)
        for i in sorted(range(len(self.slots)), key=lambda j: j in self.arrivals):
            slot = self.slots[i]
            when, x, y = self.arrivals.get(i, (slot["tick"], slot["x"], slot["y"]))
            if tick == when and i not in self.dead:
                ids = fresh.get((slot["type"], x, y))
                if ids:
                    self.ids[i] = ids.pop(0)

    def finish(self, frame, tick, remaining):
        if not self.slots:
            return []
        alive = {r[0]: r for r in frame["actorFrame"][1]}
        rows = []
        for i, slot in enumerate(self.slots):
            intact = remaining[slot["id"] - 500000000] > 0
            actor = alive.get(self.ids.get(i))
            hp = actor[4] if actor else 0
            if intact and i not in self.ids and i not in self.dead:
                if tick >= slot["tick"]:
                    raise RuntimeError(f"Unmatched guard {slot}")
                hp = None
            row = dict(slot, hp=hp)
            if hp and not intact:
                row["last"] = actor[2:4]
            rows.append(row)
        return rows
