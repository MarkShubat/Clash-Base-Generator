import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
import placement_brute  # noqa: E402


def sample_recipe():
    return {
        "name": "sample",
        "orders": [
            {"card": "Unit A", "x": 1.25, "y": 2.5, "at": 100},
            {"card": "Unit B", "x": 48.5, "y": 49, "at": 200},
        ],
    }


def test_apply_mutates_time_and_coordinates_without_mutating_source():
    recipe = sample_recipe()
    genome = ((20, 0.5, -0.75), (-40, 2.0, 1.0))
    result = placement_brute.apply(recipe, genome)
    assert result["orders"][0] == {
        "card": "Unit A", "x": 1.75, "y": 1.75, "at": 120
    }
    assert result["orders"][1] == {
        "card": "Unit B", "x": 49.0, "y": 49.0, "at": 160
    }
    assert recipe["orders"][0]["x"] == 1.25
    assert recipe["orders"][1]["at"] == 200


def test_apply_clamps_coordinates_and_time_to_engine_limits():
    recipe = sample_recipe()
    result = placement_brute.apply(recipe, ((-5000, -20, -30), (5000, 20, 30)))
    assert result["orders"][0]["at"] == 0
    assert (result["orders"][0]["x"], result["orders"][0]["y"]) == (0, 0)
    assert result["orders"][1]["at"] == 3599
    assert (result["orders"][1]["x"], result["orders"][1]["y"]) == (49, 49)


def test_apply_sorts_by_mutated_time_but_keeps_genome_tied_to_original_orders():
    recipe = sample_recipe()
    result = placement_brute.apply(recipe, ((150, 1, 0), (-100, 0, 2)))
    assert [order["card"] for order in result["orders"]] == ["Unit B", "Unit A"]
    assert result["orders"][0]["y"] == 49.0
    assert result["orders"][1]["x"] == 2.25


def test_mutate_is_reproducible_and_zero_share_preserves_genome():
    rng = __import__("random").Random(42)
    genome = ((0, 0.0, 0.0), (2, 1.0, -1.0))
    assert placement_brute.mutate(rng, genome, 20, 2.0, 0) == genome
    first = placement_brute.mutate(__import__("random").Random(7), genome, 20, 2.0, 1)
    second = placement_brute.mutate(__import__("random").Random(7), genome, 20, 2.0, 1)
    assert first == second


def test_aggregate_uses_mean_metrics_and_worst_case_tiebreakers():
    scores = (
        (3, 100, 0, -0),
        (1, 60, -2, -100),
        (2, 80, -1, -50),
    )
    fitness = placement_brute.aggregate(scores)
    assert fitness[:3] == (2.0, 80.0, -1.0)
    assert fitness[3:] == (1, -2, -50.0)


def test_aggregate_rejects_empty_panel():
    import pytest
    with pytest.raises(ValueError):
        placement_brute.aggregate(())
