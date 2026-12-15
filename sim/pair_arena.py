"""Оценка двух атак. Кэш живёт только в рамках одного запуска."""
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

    def battle(self, *args):
        result = self._battle(*args)
        self.battles += 1
        if self.progress:
            self.progress(self.battles)
        return result

    def trial(self, base, pair, seed):
        first, second = pair
        key = digest(base), digest(first), seed
        if key not in self.cache:
            self.cache[key] = self.battle(base, first, seed)
            storage.trim(self.cache, self.limit)
        a, b = district.two_attacks(self.battle, base, first, second, seed,
                                    self.carry(first), self.cache[key])
        errors = district.problems(a, b)
        if errors:
            raise ValueError(errors)
        hp = a["survivor_hp"] + (b["survivor_hp"] if a["percent"] < 100 else 0)
        return b["percent"], hp, [a["rejected"], b["rejected"]]

    def evaluate(self, base, pair, seeds):
        rows = [self.trial(base, pair, seed) for seed in seeds]
        rejected = [sorted({i for _, _, bad in rows for i in bad[j]}) for j in (0, 1)]
        score = (-mean(len(a) + len(b) for _, _, (a, b) in rows),
                 mean(p for p, _, _ in rows), mean(h for _, h, _ in rows))
        return score, rejected, mean(p == 100 for p, _, _ in rows)
