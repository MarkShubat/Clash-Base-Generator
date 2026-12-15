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
