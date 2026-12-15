import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "tools"))
import run_attack  # noqa: E402
import two_attacks as two  # noqa: E402

PALETTE = {"Hall": {"group": "hall"}, "Cannon": {"group": "defense"}, "Wall": {"group": "wall"},
           "Mine": {"group": "trap"}}
ITEMS = [{"key": key} for key in ("Hall", "Cannon", "Wall", "Mine", "Mine")]


def test_state_keeps_damage_and_spent_traps():
    remaining = two.district_remaining(PALETTE, ITEMS, {0: 50.5, 2: 10}, {3})
    assert remaining == [50.5, 0, 10, 0, 1]
    # сработавшая в прошлой атаке ловушка не взводится снова
    assert two.district_remaining(PALETTE, ITEMS, {0: 5}, set(), remaining)[3:] == [0, 1]
    assert two.district_score(PALETTE, ITEMS, remaining) == (1, 50)
    assert two.district_score(PALETTE, ITEMS, [0, 0, 10, 0, 1]) == (3, 100)


def test_only_lingering_spells_are_carried():
    cards = {"Ram": ("capital:Ram", 2, False), "Haste": ("capital:Haste", 3, True),
             "Heal": ("capital:Heal", 1, True)}
    library = {"spells": {"capital:Haste": {"stats": {3: {"waves": 2}}},
                          "capital:Heal": {"stats": {1: {"radius": 1}}}}}
    recipe = {"orders": [{"card": name, "x": 4.5, "y": 5, "at": 0} for name in cards]}
    assert two.carried_spells(recipe, cards, library) == [
        dict(type="capital:Haste", x=4.5, y=5, waves=2, level=3)]


def test_fractional_carried_spell_reaches_engine_command():
    class Bridge:
        @staticmethod
        def compile_orders(request, library, database, size, margin, end):
            rows = [*request["carry"], *request["orders"]]
            assert all(type(row["x"]) is int for row in rows)
            return {}, [{"c": {"x": 0, "y": 0}} for _ in rows]

    run_attack.allow_fractions(Bridge)
    request = {"carry": [{"x": 4.5, "y": 4}], "orders": [{"x": 6, "y": 4, "at": 0}]}
    _, commands = Bridge.compile_orders(request, None, None, 50, 0, 10)
    assert [c["c"]["x"] for c in commands] == [5 * 512, 6 * 512 + 256]


def result(percent, remaining, **extra):
    return {"percent": percent, "stars": 0, "formula": (0, percent), "remaining": remaining,
            "unrestored": [], "rejected": [], "hp_left": sum(remaining), **extra}


def test_second_attack_gets_state_and_is_checked():
    seen = []

    def battle(document, recipe, seed, state=None):
        seen.append(state)
        return result(80, [10, 0]) if state else result(50, [40, 0])

    a, b = two.two_attacks(battle, None, "a", "b", 1, ["spell"])
    assert seen[1] == {"remaining": [40, 0], "carry": ["spell"]} and not two.problems(a, b)
    assert two.problems(a, result(40, [50, 0])) == [
        "разрушенное или повреждённое восстановилось", "общий процент убыл"]
    full = result(100, [0, 0])
    assert two.two_attacks(battle, None, "a", "b", 1, [], full) == (full, full) and len(seen) == 2
