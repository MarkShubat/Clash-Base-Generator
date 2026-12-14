import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
import brute  # noqa: E402

fitness = brute.fitness


def test_fewer_rejected_deployments_wins_when_battle_result_matches():
    assert fitness(2, 96, 0, 100) > fitness(2, 96, 5, 0)


def test_remaining_hitpoints_break_ties_after_rejections():
    assert fitness(2, 96, 0, 50) > fitness(2, 96, 0, 100)


def test_battle_result_remains_primary_objective():
    assert fitness(2, 95, 10, 0) > fitness(1, 100, 0, 0)
    assert fitness(2, 96, 5, 0) > fitness(2, 95, 0, 0)
