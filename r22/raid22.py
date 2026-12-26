"""R22 objectives, balanced district batches and fixed training-panel scoring."""
import hashlib
import math
import random

OBJECTIVE = 'paired22'
MODES = ('open', 'cap5', 'cap3', 'cap0')


def target(a, b):
    if a[0] == 3 or b[0] == 3:
        return .5 * (int(a[0] == 3) - int(b[0] == 3))

    def progress(score):
        x = score[1] / 100
        return .5 * (x + x**4)

    gain = .20 * math.tanh((progress(a) - progress(b)) / .20)
    if a[0] == b[0]:
        return gain
    return (.10 if a[0] > b[0] else -.10) + .5 * gain


def targets(scores):
    if len(scores) % 2:
        raise ValueError('unpaired rollout')
    out = []
    for a, b in zip(scores[::2], scores[1::2]):
        v = target(a, b)
        out.extend([v, -v])
    return out


def schedule(slug, catalog, turn, focus):
    """One task per pair. Rotate each six-board group through every cap."""
    custom = sorted(k for k, v in catalog.items() if not v['default'])
    defaults = sorted(k for k, v in catalog.items() if v['default'])
    if len(custom) < 6 or not defaults:
        raise ValueError(f'{slug}: нужны 6 недефолтных баз и дефолт')
    block = turn // 4
    boards = [custom[(6 * block + j) % len(custom)] for j in range(6)]
    boards += [defaults[block % len(defaults)], None]
    # 25 batches x 8 = 200 tasks. Reserve one free finish comparison
    # before shuffling the other 175 slots, without changing FOCUS shares.
    special = [s for s, n in focus.items() for _ in range(2 * n)]
    if len(special) > 175:
        raise ValueError('R22: оставьте не менее 13% свободного выбора')
    pool = special + ['policy'] * (175 - len(special))
    rng = random.Random(f'R22/{slug}/{turn // 25}')
    rng.shuffle(pool)
    i = (turn % 25) * 7
    styles = pool[i:i + 7]
    finish = (block + turn) % 6
    styles.insert(finish, 'policy')
    extra = ('champion', 'mutation')[(turn + block) % 2]
    return [(bid, 'human' if bid is not None else extra,
             MODES[(turn + j) % 4], styles[j], j == finish)
            for j, bid in enumerate(boards)]


def task_seed(seed):
    # Neighbours share the forced phase and the Dragon Cliffs quota (seed // 2).
    pair = seed // 2
    return 2 * pair + random.Random(pair + 981721).randrange(2)


class Continuation(list):
    """PPO sees only the second wave, conditioned on the frozen GRU state."""
    def __init__(self, hidden):
        super().__init__()
        self.initial = hidden.detach().clone()


def collect_pair(play, jobs):
    a, b, finish = jobs
    if not finish:
        return play(a), play(b)
    fork = {}
    left = play(a, fork)
    if not fork:  # First raid finished the district. Run a normal pair.
        return left, play(b)
    right = play(b, fork)
    if not (left[3]['finishOnly'] and right[3]['finishOnly']):
        raise RuntimeError('incomplete continuation')
    return left, right


def panel(states, active, at):
    # Only fixed, non-default human training layouts. Do not peek at validation.
    rows = {}
    for slug in active:
        st = states[slug]
        for group in ('panel', 'panel21'):
            for row in st.get(group, []):
                if row['at'] != at or row.get('kind') in ('default', 'validation'):
                    continue
                bid = row['board']
                if bid not in st['catalog'] or st['catalog'][bid]['default']:
                    continue
                for mode, result in row['results'].items():
                    rows[(slug, bid, mode, row['seeds'][mode])] = result
    if not rows or {k[0] for k in rows} != set(active):
        raise ValueError('incomplete R22 control')
    identity = hashlib.sha256(repr(sorted(rows)).encode()).hexdigest()
    rank = [sum(int(r['clears']) for r in rows.values()),
            sum(int(r['stars'] >= 2) for r in rows.values()),
            sum(float(r['pct']) for r in rows.values())]
    return dict(at=at, identity=identity, n=len(rows), rank=rank)


class DropStall(RuntimeError):
    """An unplayable rollout. Never catch unrelated engine errors."""


def retry_drop_stall(play, job, fork=None):
    # The simulator seed and task stay fixed. Policy sampling continues.
    # A completed first attack in fork is reused for both continuations.
    for attempt in range(3):
        try:
            result = play(job, fork)
        except DropStall as exc:
            if attempt == 2:
                raise
            print('R22 · повтор высадки', attempt + 1, str(exc), flush=True)
            continue
        if attempt:
            result[3]['reactions']['dropRetries'] = attempt
        return result


def reject_drop(rows, start, streak, detail):
    # A refused command is not a deployment. Discard only this decision.
    del rows[start:]
    if streak + 1 >= 64:
        raise DropStall('64 consecutive refusals ' + detail)
    return streak + 1
