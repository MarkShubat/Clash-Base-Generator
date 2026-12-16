"""Оценка двух атак. Кэш живёт только в рамках одного запуска."""
from concurrent.futures import Future
from threading import Lock
from hashlib import sha256
from statistics import mean

import two_attacks as district
import coevo
import storage


def digest(value):
    return sha256(coevo.key(value).encode()).digest()


class Arena:
    def __init__(self, battle, carry, limit):
        self._battle = battle
        self.battles = 0
        self.progress = None
        self.carry = carry
        self.limit = limit
        self.cache = {}
        self.pending = {}
        self.results = {}
        self.histories = {}
        self.history_limit = 256
        self.result_limit = 0
        self.hits = self.misses = 0
        self.lock = Lock()
        self.counter_lock = Lock()

    def battle(self, *args):
        result = self._battle(*args)
        with self.counter_lock:
            self.battles += 1
            if self.progress:
                self.progress(self.battles)
        return result

    def first_attack(self, base, first, seed):
        key = digest(base), digest(first), seed
        with self.lock:
            if key in self.cache:
                return self.cache[key]
            pending = self.pending.get(key)
            if pending is None:
                future = self.pending[key] = Future()
        if pending is not None:
            return pending.result()
        try:
            result = self.battle(base, first, seed)
            with self.lock:
                self.cache[key] = result
                storage.trim(self.cache, self.limit)
            future.set_result(result)
            return result
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                del self.pending[key]

    def trial(self, base, pair, seed):
        return self._trial(base, pair, seed)[:4]

    def _trial(self, base, pair, seed):
        first, second = pair
        initial = self.first_attack(base, first, seed)
        a, b = district.two_attacks(self.battle, base, first, second, seed,
                                    self.carry(first), initial)
        errors = district.problems(a, b)
        if errors:
            raise ValueError(errors)
        hp = a["survivor_hp"] + (b["survivor_hp"] if a["percent"] < 100 else 0)
        def timeline(result):
            history = result.get("zones")
            if history is None:
                return None
            # -1 is the end of the wave, never a command tick. Do not mutate first-attack cache.
            return {**history, -1: sum(1 << i for i, hp in enumerate(result["remaining"]) if hp <= 0)}
        zones = (timeline(a), timeline(b) if a["percent"] < 100 else None)
        observed = (a.get("observed", ()), b.get("observed", ()) if a["percent"] < 100 else ())
        return b["percent"], hp, [a["rejected"], b["rejected"]], b["building_hp"], b.get("stars"), zones, observed

    def training_histories(self, base, pair, seeds):
        return tuple(row[0] for row in self.training_drops(base, pair, seeds))

    def training_drops(self, base, pair, seeds):
        with self.lock:
            return self.histories.get((digest([base, pair]), tuple(seeds)), ())

    def cached_trial(self, key, base, pair, seed):
        # Only compact results here. Training and verification use disjoint seeds.
        with self.lock:
            if key in self.results:
                self.hits += 1
                return self.results[key]
            self.misses += 1
        row = self._trial(base, pair, seed)
        with self.lock:
            self.results[key] = row
            storage.trim(self.results, self.result_limit)
        return row

    def evaluate(self, base, pair, seeds, stars=False):
        seeds = tuple(seeds)
        key = digest([base, pair])
        if self.result_limit:
            rows = [self.cached_trial((key, s), base, pair, s) for s in seeds]
        else:
            rows = [self._trial(base, pair, seed) for seed in seeds]
        if rows and rows[0][5][0] is not None:
            # Also retain the latest parent panel when pair result caching is off.
            with self.lock:
                self.histories.pop((key, seeds), None)
                self.histories[key, seeds] = tuple((r[5], r[6], r[2]) for r in rows)
                storage.trim(self.histories, self.history_limit)
        outcomes = [r[4] for r in rows]
        rows = [r[:4] for r in rows]
        rejected = [sorted({i for _, _, bad, _ in rows for i in bad[j]}) for j in (0, 1)]
        score = (-mean(len(a) + len(b) for _, _, (a, b), _ in rows),
                 mean(p for p, _, _, _ in rows), mean(h for _, h, _, _ in rows),
                 -mean(left for _, _, _, left in rows))
        if stars:
            if any(s not in (0, 1, 2, 3) for s in outcomes):
                raise ValueError("Нет накопительных звёзд после двух атак")
            score += (mean(outcomes), mean(s >= 2 for s in outcomes))
        return score, rejected, mean(p == 100 for p, _, _, _ in rows)
