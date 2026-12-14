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
    assert len(recipes) >= 2
    for path in recipes:
        recipe = layout.read_json(path)
        assert recipe["name"] == path.stem
        cards = {**{o["card"]: (o["card"], 1, False) for o in recipe["orders"]}, **CARDS}
        request = run_attack.request_for(VALID, recipe, cards)
        assert len(request["orders"]) == sum(a["count"] for a in request["army"])


def test_recipe_outside_zone_is_reported_not_blocked(capsys):
    orders = [{"card": "Mountain Golem", "x": x, "y": y, "at": 0} for x, y in ((43, 37), (20, 20))]
    request = run_attack.request_for(VALID, {"district": "GolemQuarryDistrict", "orders": orders}, CARDS)
    assert len(request["orders"]) == 2
    assert "вне стартовой зоны 2" in capsys.readouterr().out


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


def test_explain_rejected_drop_uses_standing_buildings():
    order = {"x": 35.3, "y": 34.9, "at": 10}
    board = layout.read_json(ROOT / "examples/golem_quarry/gq_dh5_default_valid.json")["board"]
    assert "мешает" in run_attack.explain(board, order, [])
    razed = [[0, [[i, 0] for i in range(len(board["items"]))], []]]
    assert "причина другая" in run_attack.explain(board, order, razed)


def test_brute_search_keeps_order_and_finds_better_timing():
    recipe = {"orders": [{"card": "A", "at": 0}, {"card": "B", "at": 40}]}

    def score(variant, seed):
        at = {o["card"]: o["at"] for o in variant["orders"]}
        assert [o["at"] for o in variant["orders"]] == sorted(at.values())
        return 0, at["B"], 0

    found = run_attack.brute.search(recipe, score, 60, 20, 4, 2, run_attack.random.Random(1))
    assert found[0][0][1] > 40
