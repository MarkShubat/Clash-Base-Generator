"""Лимиты армии Столицы (config/capital_army.json): места в рецепте и сверка с данными движка."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path=ROOT / "config/capital_army.json"):
    return json.loads(Path(path).read_text())


def spaces(recipe, config):
    """(места войск, места заклинаний) по высадкам рецепта; одна высадка - одна карта."""
    cost = {name: unit["spaces"] for name, unit in config["units"].items()}
    troops = sum(cost.get(o["card"], 0) for o in recipe["orders"])
    spells = sum(config["spells"].get(o["card"], 0) for o in recipe["orders"])
    return troops, spells


def problems(recipe, config):
    """Нарушения лимитов и неизвестные карты; пусто - армия допустима."""
    found = sorted({o["card"] for o in recipe["orders"]
                    if o["card"] not in config["units"] and o["card"] not in config["spells"]})
    found = [f"нет данных о местах: {', '.join(found)}"] if found else []
    troops, spells = spaces(recipe, config)
    if troops > config["troop_spaces"]:
        found.append(f"войска {troops} > {config['troop_spaces']}")
    if spells > config["spell_spaces"]:
        found.append(f"заклинания {spells} > {config['spell_spaces']}")
    return found


def summary(recipe, config):
    troops, spells = spaces(recipe, config)
    line = f"армия {recipe['name']}: {troops}/{config['troop_spaces']} мест, {spells}/{config['spell_spaces']} заклинаний"
    return "; ".join([line, *problems(recipe, config)])


def carry_mismatch(library, cards, config):
    """Заклинания, у которых правило переноса в движке (waves > 0) расходится с конфигом."""
    wrong = []
    for name, (key, level, spell) in cards.items():
        if spell and name in config["spells"]:
            carried = library["spells"][key]["stats"][level].get("waves", 0) > 0
            if carried != (name not in config["not_carried"]):
                wrong.append(f"{name}: движок {'переносит' if carried else 'не переносит'}")
    return wrong


def counts(recipe):
    return Counter(o["card"] for o in recipe["orders"])
