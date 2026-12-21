import random
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "sim"), str(ROOT / "tools")]

import army
import army_genome
import base_genome
import drops
import pair_adaptive as adaptive
import pair_islands
import two_attacks
from pair_arena import Arena


class ReinforcementTest(unittest.TestCase):
    def setUp(self):
        self.limits = army.load()
        self.recipe = dict(orders=[dict(card=c, x=0, y=0, at=t) for c, t in [
            ("Mega Sparky", 0), ("Endless Haste", 0), ("Super Giant", 200),
            ("Super Giant", 200), ("Mega Sparky", 400), ("Siege Cart Squad", 400)]])
        self.pair = [self.recipe, self.recipe]

    def test_visible_only_before_order(self):
        items = [dict(key=k) for k in ("A", "B", "T", "H")]
        palette = dict(A=dict(group="wall"), B=dict(group="hall"),
                       T=dict(group="trap"), H=dict(group="building", hidden=True))
        frames = {0: {1: 50, 3: 40}, 99: {1: 10}, 100: {}}
        h = two_attacks.deployment_history(items, palette, frames, [0, 50, 0, 40], {20: 99, 30: 101})
        self.assertEqual(h, {0: 1, 20: 1})

    def test_common_cells_group_and_prefix(self):
        histories = [{0: 0, 200: 1, 400: 3}, {0: 0, 200: 1, 400: 1}]
        cells = lambda mask: {(i, 0) for i in range(mask + 1)}
        original = self.recipe["orders"]
        sizes = set()
        for seed in range(30):
            r = adaptive.reinforce(random.Random(seed), self.recipe, self.limits["spells"], histories, cells)
            self.assertEqual(drops.snap(r, cells(0), self.limits["spells"]), r)
            self.assertEqual(r["orders"][:2], original[:2])
            changed = [o for o in r["orders"] if o.get("late")]
            sizes.add(len(changed))
            self.assertEqual({o["x"] for o in changed}, {1})
            self.assertEqual(army.spaces(r, self.limits), (250, 3))
        self.assertIn(1, sizes)
        self.assertGreater(max(sizes), 1)
        self.assertFalse(any(o.get("late") for o in original))
        histories[1] = {0: 1, 200: 1, 400: 1}
        self.assertIsNone(adaptive.reinforce(random.Random(0), self.recipe, self.limits["spells"], histories, cells))

    def test_both_operators_and_seed_isolation(self):
        def battle(base, recipe, seed, state=None):
            mask = 1 if state else 0
            return dict(percent=50, formula=(1, 50), remaining=[0, 1], survivor_hp=0,
                        building_hp=1, rejected=[], unrestored=[], zones={0: mask, 200: mask+1})
        for limit in (0, 32):
            arena = Arena(battle, lambda r: [], 32)
            arena.result_limit = limit
            train = range(1, 3)
            for _ in range(2):
                row = (*arena.evaluate({}, self.pair, train), self.pair)
            self.assertFalse(arena.training_histories({}, self.pair, range(3, 5)))
            search = SimpleNamespace(arena=arena, limits=self.limits, cfg=base_genome.load(),
                                     after_cells=lambda b, dead: {(0, 0), (max(dead)+1, 0)})
            with patch.object(adaptive.spells, "targets", return_value={}):
                policy = adaptive.Policy(search, {}, random.Random(1), {}, train, 23, {(0, 0)})
            policy.counts, policy.extra_spell, policy.parents = [2], 1, [[row], [row]]
            for k in (0, 1):
                op = f"reinforce{k+1}"
                with patch.object(adaptive, "pick", side_effect=["move", op]), \
                     patch.object(adaptive.spells, "edit", return_value=self.recipe):
                    children, labels = policy.children(0, {}, [row], None, pair_islands.fill_wave, None)
                self.assertEqual(labels[1][0], op)
                self.assertEqual(children[1][1-k], self.recipe)
                self.assertTrue(any(o["x"] == k+1 for o in children[1][k]["orders"]))
            self.assertEqual(arena.battles, 4 if limit else 6)

    def test_worker_samples_native_tick_before_command(self):
        palette = {"Hall": {"group": "hall"}, "Tower": {"group": "defense"}}
        catalogue = {"modes": {"capital": palette}}
        native = SimpleNamespace(registry=lambda db: (None, None, {}), native_tick=lambda t: 5000,
                                 layout=lambda *args: ({}, {10: (0, 0, 0), 11: (1, 0, 0)}, 50, 4),
                                 compile_orders=lambda *args: ({}, []), globals_for=lambda t: {},
                                 resume_district=lambda *args: None)
        serve = SimpleNamespace(native_trial=native, DATABASE=None, TEMPLATE=None,
                                village_editor=SimpleNamespace(catalogue=lambda: [catalogue]))

        def run(replay, samples, **kwargs):
            self.assertIn(624, samples)
            self.assertNotIn(624, kwargs["actor_ticks"])
            frames = [dict(tick=t, buildings=[dict(id=10, hp=10)] +
                           ([dict(id=11, hp=5)] if t < 624 else [])) for t in samples]
            return dict(frames=frames, defenseFrames=[], stars=1, destruction=50)

        request = dict(board=dict(items=[dict(key="Hall"), dict(key="Tower")]))
        battle = two_attacks.district_battle(serve, SimpleNamespace(run=run), {}, {}, trace=True)
        with patch.object(two_attacks.layout, "engine_board", return_value={}), \
             patch.object(two_attacks.attack, "request_for", return_value=request), \
             patch.object(two_attacks.attack, "deployment_observations", return_value=([(2, 625, 1)], [625, 626])), \
             patch.object(two_attacks.attack, "rejected_deployments", return_value=[]):
            self.assertEqual(battle({}, self.recipe, 9)["zones"], {0: 0, 200: 2})

    def test_remove_then_fill(self):
        rng = random.Random(2)
        child = army_genome.mutate_army(rng, self.recipe, self.limits, dict(weights={"remove": 1}, refill=0))
        self.assertLess(army.spaces(child, self.limits)[0], 250)
        self.assertEqual(army.spaces(pair_islands.fill_wave(rng, child, self.limits), self.limits), (250, 3))

    def test_weight_and_observed_orders(self):
        def battle(base, recipe, seed, state=None):
            start = int(state is not None)
            return dict(percent=50, formula=(1, 50), remaining=[0, 1], survivor_hp=0,
                        building_hp=1, rejected=[2] if seed == 2 else [], unrestored=[],
                        observed=(2, 3), zones={0: start, 200: 3})
        arena = Arena(battle, lambda r: [], 32)
        arena.result_limit = 32
        train = range(1, 3)
        row = (*arena.evaluate({}, self.pair, train), self.pair)
        search = SimpleNamespace(arena=arena, limits=self.limits, cfg=base_genome.load(),
                                 after_cells=lambda b, dead: {(0, 0)} | {(i+1, 0) for i in dead})
        for weight in (1, 2):
            search.reinforce_weight = weight
            with patch.object(adaptive.spells, "targets", return_value={}):
                policy = adaptive.Policy(search, {}, random.Random(1), {}, train, 23, {(0, 0)})
            policy.counts, policy.extra_spell, policy.parents = [2], 1, [[row], [row]]
            with patch.object(adaptive, "pick", side_effect=["move", "reinforce1"]) as pick, \
                 patch.object(adaptive.spells, "edit", return_value=self.recipe):
                policy.children(0, {}, [row], None, pair_islands.fill_wave, None)
            choices = pick.call_args.args[2]
            for op in ("reinforce1", "reinforce2"):
                self.assertEqual(choices.count(op), weight)
            self.assertIn("redeploy", choices)
            child = dict(orders=[dict(o, x=x, late=True) for o, x in
                                 zip(self.recipe["orders"], [0, 0, 2, 1, 2, 2])])
            pair = [child, child]
            arena.evaluate({}, pair, train)
            for k in (1, 2):
                policy.observe(f"reinforce{k}", self.pair, pair)
            metrics = policy.metrics([pair])
            self.assertIn("opened1=3/4", metrics)
            self.assertIn("opened2=1/4", metrics)
            self.assertIn("reinforce_rejected2=1", metrics)
