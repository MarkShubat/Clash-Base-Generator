"""Offline R22 probes. Add extracted trainer and trainer/sim to PYTHONPATH."""
from rl.engine import Drop


def probe(engine, base, recipe, seed, tick, card, cells, *, state=None, prefix=(),
          offsets=((256, 256), (0, 0), (0, 511), (511, 0), (511, 511))):
    """Replay accepted (tick, Drop) pairs. Use one troop card, never a spell."""
    if engine.cards[card][2]:
        raise ValueError("deployment probe requires a troop")
    baseline = None
    prefix = tuple(prefix)
    offsets = tuple(offsets)
    for x, y in cells:
        for dx, dy in offsets:
            if not (0 <= dx < 512 and 0 <= dy < 512):
                raise ValueError("offset outside cell")
            with engine.session(base, recipe, seed, state) as b:
                if b.pending:
                    b.step(b.tick + len(b.pending))
                for at, drop in prefix:
                    if b.tick < at:
                        b.step(at)
                    if b.tick != at or b.try_drop(drop) is None:
                        raise RuntimeError(f"prefix diverged at {at}")
                if b.tick < tick:
                    b.step(tick)
                if b.tick != tick or b.done or b.pending:
                    raise RuntimeError("target tick unavailable")
                mask = frozenset(b.reachable())
                signature = (b.observe(), mask, b.inventory.copy())
                if baseline is None:
                    baseline = signature
                elif baseline != signature:
                    raise RuntimeError("different pre-drop states")
                accepted = b.try_drop(Drop(card, x + dx/512 - .5, y + dy/512 - .5)) is not None
            allowed = (x, y) in mask
            yield dict(seed=seed, tick=tick, card=card, x=x, y=y, dx=dx, dy=dy,
                       allowed=allowed, accepted=accepted,
                       error=None if accepted == allowed else
                       ("false_negative" if accepted else "false_positive"))
