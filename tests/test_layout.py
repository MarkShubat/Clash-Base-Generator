import copy
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import layout  # noqa: E402

SPEC = importlib.util.spec_from_file_location("run_attack", ROOT / "sim/run_attack.py")
run_attack = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(run_attack)

VALID = layout.read_json(ROOT / "examples/golem_quarry/valid.board.json")


def broken(**changes):
    document = copy.deepcopy(VALID)
    document["board"]["items"][0].update(changes)
    return layout.validate(document)


def test_valid_board_roundtrip():
    assert layout.validate(VALID) == []
    assert layout.engine_board(VALID) == VALID


def test_author_dh5_plan_is_rejected_for_terrain_only():
    problems = layout.validate(layout.read_json(ROOT / "examples/golem_quarry/invalid_dh5.author-plan.json"))
    assert len(problems) == 4
    assert all("стоит на mountain" in text for text in problems)


def test_rejects_broken_items():
    assert any("неизвестный" in p for p in broken(key="Nope"))
    assert any("вне поля" in p for p in broken(x=50))
    assert any("уровень" in p for p in broken(level=6))
    first = VALID["board"]["items"][0]
    document = copy.deepcopy(VALID)
    document["board"]["items"][1].update(x=first["x"], y=first["y"])
    assert any("пересекается" in p for p in layout.validate(document))
    assert any("mode" in p for p in broken(mode="air-ish"))


def test_requires_one_hall_and_real_obstacles():
    document = copy.deepcopy(VALID)
    document["board"]["items"] = [i for i in document["board"]["items"] if i["key"] != "District Hall"]
    assert any("ратуш: 0" in p for p in layout.validate(document))
    document = copy.deepcopy(VALID)
    document["board"]["obstacles"] = []
    assert any("obstacles" in p for p in layout.validate(document))


def test_every_district_has_obstacles_entry():
    for district_id in layout.DISTRICTS:
        assert isinstance(layout.district_obstacles(district_id), list)


def test_inventory_names_exist_and_district_levels_match():
    data = layout.read_json(ROOT / "data/processed/inventory.json")["districts"]
    assert len(data) == 9
    for slug, cap in layout.DISTRICTS.values():
        assert set(data[slug]) <= set(layout.definitions())
        assert all(len(counts) == cap for counts in data[slug].values())


def test_count_report():
    excess, missing = layout.count_report(VALID)
    assert excess == {"Giant Cannon": (1, 0), "Wooden Cabin": (2, 0)}
    assert sum(missing.values()) == 41
    document = copy.deepcopy(VALID)
    hall = next(i for i in document["board"]["items"] if i["key"] == "District Hall")
    hall["level"] = 1
    assert layout.count_report(document)[0]["Cannon"] == (11, 8)


CARDS = run_attack.resolve_cards({
    "units": {f"capital:{n}": {"levels": [1, 5]} for n in
              ("Mountain Golem", "Hog Squad", "Super Barbarian", "Battle Ram")},
    "spells": {f"capital:{n}": {"levels": [1, 5]} for n in ("Endless Haste", "Capital Frost", "Capital Lightning")},
})


def test_every_recipe_builds_a_request():
    recipes = sorted((ROOT / "scenarios/golem_quarry").glob("*.json"))
    assert len(recipes) == 2
    for path in recipes:
        recipe = layout.read_json(path)
        assert recipe["name"] == path.stem
        request = run_attack.request_for(VALID, recipe, CARDS)
        assert len(request["orders"]) == sum(a["count"] for a in request["army"])


def test_recipe_rejects_drop_near_building():
    # (43,37) — рядом с Wooden House: libg отклонил эту клетку 2026-12-14.
    assert (43, 37) in layout.red_zone(VALID["board"]["items"])
    recipe = {"district": "GolemQuarryDistrict", "orders": [{"card": "Mountain Golem", "x": 43, "y": 37, "at": 0}]}
    try:
        run_attack.request_for(VALID, recipe, CARDS)
    except ValueError as error:
        assert "запретной зоне" in str(error)
    else:
        raise AssertionError("ожидалась ошибка")


def test_recipe_rejects_drop_outside_zone():
    recipe = {"district": "GolemQuarryDistrict", "orders": [{"card": "Mountain Golem", "x": 20, "y": 20, "at": 0}]}
    try:
        run_attack.request_for(VALID, recipe, CARDS)
    except ValueError as error:
        assert "не в зоне высадки" in str(error)
    else:
        raise AssertionError("ожидалась ошибка")


def test_show_windows_cover_every_order():
    ats = [0, 0, 430, 441, 900, 3599]
    spans = run_attack.windows([{"at": at} for at in ats])
    assert all(any(a <= at < b and b - a <= 480 for a, b in spans) for at in ats)


def test_fractional_points_reach_engine_command():
    class Bridge:
        @staticmethod
        def compile_orders(request, library, database, size, margin, end):
            assert all(type(o["x"]) is int for o in request["orders"])
            return {}, [{"c": {"x": o["x"] * 512 + 256, "y": 0}} for o in request["orders"]]

    run_attack.allow_fractions(Bridge)
    orders = [{"x": 4, "y": 4, "at": 0}, {"x": 4.5, "y": 4, "at": 1}]
    _, commands = Bridge.compile_orders({"orders": orders}, None, None, 50, 0, 10)
    assert [c["c"]["x"] for c in commands] == [4 * 512 + 256, 5 * 512]
