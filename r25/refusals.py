"""Wave-local memory. Only the command receipt and agent observations are inputs."""


class Refusals:
    def __init__(self):
        self.until = {}
        self.events = []

    def record(self, tick, card, x, y, dx, dy, spell, jumps):
        if len(self.events) < 32:
            self.events.append(dict(tick=int(tick), card=str(card), cell=[int(x), int(y)],
                                    offset=[int(dx), int(dy)], spell=bool(spell),
                                    jumps=[list(map(int, j)) for j in jumps]))
        if not spell:
            # A different offset can work, so never ban the tile for the whole wave.
            self.until[x, y] = tick + 64

    def mask(self, plane, tick):
        if not self.until:
            return
        self.until = {p: end for p, end in self.until.items() if tick <= end}
        active = [(x, y) for x, y in self.until if plane[y, x]]
        if len(active) == plane.nonzero()[0].size:
            # Never remove the last legal action. Streak protection still applies.
            active = active[1:]
        for x, y in active:
            plane[y, x] = 0
