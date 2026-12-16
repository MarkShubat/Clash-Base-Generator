"""Read-only district opponents. Only attack recipes can migrate out."""
from pathlib import Path
import sys

import layout
from pair_arena import digest
import pair_islands

ROOT = Path(__file__).resolve().parents[1] / "hall_of_fame"
PERIOD = 6


def discover(reference, cells, root=None):
    district = layout.board_of(reference)[0]
    folder = (root or ROOT) / layout.DISTRICTS[district][0]
    found = {}
    for path in sorted(folder.glob("*.json")):
        try:
            doc = layout.read_json(path)
            if layout.board_of(doc)[0] != district:
                raise ValueError("другой район")
            errors = layout.validate(doc)
            if errors:
                raise ValueError(errors[0])
            if layout.count_report(doc)[0]:
                raise ValueError("превышен лимит объектов")
            base = layout.engine_board(doc)
            if not cells(base):
                raise ValueError("нет доступной высадки")
            # Item order does not distinguish layouts. Preserve it in actual battles.
            key = digest(sorted(digest(i).hex() for i in base["board"]["items"])).hex()
            if key in found:
                print(f"Human Hall: дубль {path.name}", file=sys.stderr)
            else:
                found[key] = base
                print(f"Human Hall: {key[:12]} {path.name}", flush=True)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            print(f"Human Hall: пропуск {path}: {exc}", file=sys.stderr)
    return found


def train(search, state, out, rng, batch, seeds):
    archive = state.get("human_runs", {})
    key = min(search.humans, key=lambda k: (archive.get(k, {}).get("last_visit", 0), k))
    base = search.humans[key]
    old = archive.get(key, {})
    age = old.get("age", 0) + 1
    context = dict(old, hall=state["hall"], adaptive=state.get("adaptive"),
                   champions=state.get("champions", []))
    benchmark = old.get("benchmark")
    if benchmark is None:
        audit = range(80_000_000, 80_000_003)
        rows = batch(base, context["champions"], audit) if context["champions"] else []
        benchmark = dict(count=len(rows), seed=audit.start,
                         damage=max((r[0][1] for r in rows), default=0),
                         clears=sum(r[0][0] == 0 and pair_islands.success(r) >= 2/3 for r in rows))
    ranked, islands, _, details, generated = pair_islands.evolve(
        search, context, rng, base, batch, seeds, age)
    best = ranked[0]
    run = dict(age=age, last_visit=out["generation"], islands=islands, benchmark=benchmark, score=best[0],
               openings=search.openings if context["adaptive"] else [])
    out.update(human_runs={**archive, key: run}, human_clock=0,
               phase_generation=state.get("phase_generation", 0))
    if best[0][0] == 0:
        out["human_guest"] = best[3]
    details += (f" human_id={key[:12]} human_age={age}"
                f" human_champions={benchmark['clears']}/{benchmark['count']}"
                f" human_max_damage={benchmark['damage']}")
    return key, base, ranked, details, generated
