"""Экономное хранение прогонов коэволюции: перезапись вместо накопления (лимиты - config/coevolution.json)."""
import json
import re
from pathlib import Path


def save_json(path, document):
    """Атомарная компактная запись: прерывание не портит файл."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    temporary.replace(path)


def save_generation(folder, generation, state, keep):
    """state.json - всегда последний; state.<поколение>.json - только последние keep штук (кроме последнего)."""
    folder = Path(folder)
    save_json(folder / "state.json", state)
    if keep > 1:
        save_json(folder / f"state.{generation:06d}.json", state)
    old = sorted(folder.glob("state.[0-9]*.json"), key=lambda p: int(re.search(r"\d+", p.name).group()))
    for path in old[:max(0, len(old) - (keep - 1))]:
        path.unlink()


def keep_best(folder, entries, limit, name="elite"):
    """entries - [(оценка, документ)]; на диске остаются limit лучших (меньше - лучше), остальные удаляются."""
    folder = Path(folder)
    best = sorted(entries, key=lambda e: e[0])[:limit]
    folder.mkdir(parents=True, exist_ok=True)
    for path in folder.glob(f"{name}_*.json"):
        path.unlink()
    for rank, (_, document) in enumerate(best, 1):
        save_json(folder / f"{name}_{rank}.json", document)


def folder_mb(folder):
    return sum(p.stat().st_size for p in Path(folder).rglob("*") if p.is_file()) / 1e6


def trim(cache, limit):
    """Ограничение размера кэша боёв в памяти: самые старые записи выбрасываются (порядок вставки)."""
    while len(cache) > limit:
        del cache[next(iter(cache))]


METRICS_LIMIT = 250


def record_metrics(folder, line):
    """Keep the latest distinct generations, preserving legacy audit seeds."""
    path = folder / "metrics.log"
    rows = {}
    seeds = {}
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for entry in stream:
                number, _, fields = entry.strip().partition(" ")
                if not number.isdecimal() or not fields.startswith("score="):
                    continue
                rows[int(number)] = entry.rstrip()
                if "event=confirmed " in fields:
                    match = re.search(r"\bverify_seed=(\d+)", fields)
                    if match:
                        seeds[number] = int(match[1])
    rows[int(line.split()[0])] = line
    if len(rows) > METRICS_LIMIT and seeds:
        index = folder / "legacy_verify_seeds.json"
        old = json.loads(index.read_text()) if index.exists() else {}
        if old != old | seeds:
            save_json(index, old | seeds)
    tmp = path.with_suffix(".log.tmp")
    tmp.write_text("".join(rows[n] + "\n" for n in sorted(rows)[-METRICS_LIMIT:]), encoding="utf-8")
    tmp.replace(path)
