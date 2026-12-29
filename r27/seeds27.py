"""Shared R27 seed contract. Python standard library only (also used by E7)."""
import hashlib


def derive(seed, domain):
    if type(seed) is not int or not 0 <= seed <= 0x7fffffff:
        raise ValueError("Invalid raid seed")
    data = f"R27/{domain}/{seed}".encode("ascii")
    return int.from_bytes(hashlib.sha256(data).digest()[:4], "big") & 0x7fffffff


def pair(seed):
    a, b = (derive(seed, f"wave/{w}") for w in (1, 2))
    return [a, b if b != a else b ^ 1]


def fields(seed):
    return dict(seed=seed, seedSchema=2, waveSeeds=pair(seed))


def read(record):
    seed = record["seed"]
    expected = pair(seed)
    version = record.get("seedSchema", 1)
    if type(version) is int and version == 1 and "waveSeeds" not in record:
        return [seed, seed]
    actual = record.get("waveSeeds")
    if type(version) is not int or version != 2 or actual != expected or any(type(s) is not int for s in actual):
        raise ValueError("Invalid waveSeeds or seedSchema")
    return actual


def raid_seed(sample, training):
    return derive(sample // 2, "train") if training else sample


def draw(dist, generator):
    if generator is None:
        return dist.sample()
    import torch
    p = dist.probs
    return torch.multinomial(p.reshape(-1, p.shape[-1]), 1, generator=generator).reshape(p.shape[:-1])
