import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sim"))
import brute  # noqa: E402

fitness = brute.fitness


SPEC = __import__("importlib.util").util.spec_from_file_location("run_attack", ROOT / "sim/run_attack.py")
run_attack = __import__("importlib.util").util.module_from_spec(SPEC)
SPEC.loader.exec_module(run_attack)


def test_deployment_observations_sample_only_troop_command_edges():
    request = {
        "carry": [{"type": "spell"}],
        "orders": [
            {"type": "unit"},
            {"type": "spell"},
            {"type": "unit", "power": "unit"},
            {"type": "unit"},
        ],
    }
    commands = [{"c": {"base": {"t": tick}}} for tick in (2, 10, 12, 13, 14)]
    library = {"units": {"unit": {"members": [{"actor": "ActorUnit"}]}}, "spells": {"spell": {}}}
    deployments, ticks = run_attack.deployment_observations(request, commands, library, 100)
    assert deployments == [(0, 10, "ActorUnit"), (3, 14, "ActorUnit")]
    assert ticks == [10, 11, 14, 15]


def test_rejected_deployments_match_native_trial_appearance_rule():
    result = {
        "actorFrames": [
            [10, [[1, 100, 0, 0, 100, 100]]],
            [11, [[1, 100, 0, 0, 100, 100], [2, 200, 0, 0, 100, 100]]],
            [20, [[1, 100, 0, 0, 100, 100], [2, 200, 0, 0, 100, 100]]],
            [21, [[1, 100, 0, 0, 100, 100], [2, 200, 0, 0, 100, 100]]],
        ],
        "actorVisualFrames": [
            [11, [[1, 1, 1, 0, 0, 0, 0], [2, 0, 1, 0, 0, 0, 0]]],
            [21, [[1, 1, 1, 0, 0, 0, 0], [2, 1, 1, 0, 0, 0, 0]]],
        ],
    }
    assert run_attack.rejected_deployments(
        result, [(0, 10, "ActorUnit"), (1, 20, "ActorUnit")], {100: "Other", 200: "ActorUnit"}
    ) == [1]


def test_fewer_rejected_deployments_wins_when_battle_result_matches():
    assert fitness(2, 96, 0, 100) > fitness(2, 96, 5, 0)


def test_remaining_hitpoints_break_ties_after_rejections():
    assert fitness(2, 96, 0, 50) > fitness(2, 96, 0, 100)


def test_battle_result_remains_primary_objective():
    assert fitness(2, 95, 10, 0) > fitness(1, 100, 0, 0)
    assert fitness(2, 96, 5, 0) > fitness(2, 95, 0, 0)
