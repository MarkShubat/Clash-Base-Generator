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


def resume(doc, request, state, native, placed, catalogue):
    buildings = doc["level"]["buildings"]
    native.resume_district(doc, request, placed, catalogue)
    if state is None:
        return
    expected = list(slots(request["board"]["items"]))
    guards = state.get("guards", [])
    request["_previous_guards"] = guards
    if len(expected) != len(guards):
        raise ValueError("Missing garrison history. Replay wave one with R21.3.")
    rows, temporary = [], {}
    for slot, saved in zip(expected, guards, strict=True):
        hp = saved["hp"]
        if (
            hp is None
            and slot["tick"] == 68
            and slot["id"] in placed
            and all(saved[k] == v for k, v in slot.items())
        ):
            continue
        if (
            any(saved[k] != v for k, v in slot.items())
            or type(hp) is not int
            or not 0 <= hp <= 100000000
        ):
            raise ValueError("Invalid guard slot")
        identity = slot["id"]
        if identity not in placed and hp:
            temporary[identity] = slot["tick"]
        rows.append(dict(slot, hp=hp, remove=0))
    if temporary:
        # Keep the native source only until its last surviving actor has spawned.
        # It stays outside placed, the score, observations and deployment mask.
        doc["level"]["buildings"] = [
            b for b in buildings if b["id"] in placed or b["id"] in temporary
        ]
    restore = []
    for row in rows:
        last = temporary.get(row["id"])
        if last is not None and row["tick"] <= last:
            row["remove"] = int(row["tick"] == last)
        elif row["id"] not in placed:
            continue
        restore.append(row)
    if restore:
        doc["districtGuards"] = restore


class Garrison:
    def __init__(self, request):
        self.slots = list(slots(request["board"]["items"]))
        self.dead = {
            i for i, g in enumerate(request.get("_previous_guards", [])) if g["hp"] == 0
        }
        self.boundaries = sorted({s["tick"] for s in self.slots})
        self.ids = {}

    def capture(self, tick, frame):
        if tick not in self.boundaries:
            return
        defenders = {r[0] for r in frame["actorVisualFrame"][1] if r[1] == 1}
        fresh = {
            (kind, x, y): uid
            for uid, kind, x, y, *_ in frame["actorFrame"][1]
            if uid in defenders and uid not in self.ids.values()
        }
        for i, slot in enumerate(self.slots):
            if tick == slot["tick"]:
                uid = fresh.get((slot["type"], slot["x"], slot["y"]))
                if uid is not None:
                    self.ids[i] = uid

    def finish(self, frame, tick, remaining):
        if not self.slots:
            return []
        alive = {r[0]: r[4] for r in frame["actorFrame"][1]}
        rows = []
        for i, slot in enumerate(self.slots):
            intact = remaining[slot["id"] - 500000000] > 0
            if intact and i not in self.ids and i not in self.dead:
                if tick >= slot["tick"]:
                    raise RuntimeError(f"Unmatched native guard {slot}")
                # Early termination before the second giant could leave its post.
                hp = None
            else:
                hp = alive.get(self.ids.get(i), 0)
            rows.append(dict(slot, hp=hp))
        return rows
