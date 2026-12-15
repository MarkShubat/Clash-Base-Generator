import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))
import army  # noqa: E402
import layout  # noqa: E402

CONFIG = army.load()


def order(card):
    return {"card": card, "x": 1, "y": 1, "at": 0}


def test_baseline_army_uses_exactly_the_limits():
    recipe = layout.read_json(ROOT / "scenarios/golem_quarry/baseline/scenario.json")
    assert army.spaces(recipe, CONFIG) == (250, 7)
    assert army.problems(recipe, CONFIG) == []


def test_over_limit_and_unknown_cards_are_reported():
    recipe = {"name": "t", "orders": [order("Mountain Golem"), order("Mega Sparky"), order("Rage"), order("Heal"),
                                      order("Heal"), order("Dragon Rider")]}
    assert army.problems(recipe, CONFIG) == [
        "нет данных о местах: Dragon Rider", "войска 260 > 250", "заклинания 9 > 7"]


def test_config_names_match_attack_editor_cards():
    editor = (ROOT / "web/layout-editor/attack.js").read_text()
    assert all(f'"{name}"' in editor for name in (*CONFIG["units"], *CONFIG["spells"]))


def test_carry_rule_mismatch_is_listed():
    library = {"spells": {"capital:Lightning": {"stats": {1: {"waves": 1}}},
                          "capital:Heal": {"stats": {1: {"waves": 2}}}}}
    cards = {"Lightning": ("capital:Lightning", 1, True), "Heal": ("capital:Heal", 1, True)}
    assert army.carry_mismatch(library, cards, CONFIG) == ["Lightning: движок переносит"]
