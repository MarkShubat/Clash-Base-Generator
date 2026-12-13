import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class GolemQuarryNativeLayoutFixtureTests(unittest.TestCase):
    def test_author_plan_maps_to_max_level_native_board(self):
        plan = json.loads((ROOT / "web/layout-editor/examples/golem_quarry_dh5/invalid/golem_quarry_dh5.json").read_text())
        native = json.loads((ROOT / "web/layout-editor/examples/golem_quarry_dh5/engine/golem_quarry_native_layout.json").read_text())
        catalog = json.loads((ROOT / "web/layout-editor/data/object_catalog.json").read_text())
        topology = json.loads((ROOT / "district_topologies/golem_quarry_topology.json").read_text())

        self.assertEqual(plan["project"]["kind"], "capital")
        self.assertEqual(plan["project"]["boards"][0]["id"], "GolemQuarryDistrict")
        self.assertEqual(native["kind"], "capital")
        self.assertEqual(native["board"]["id"], "GolemQuarryDistrict")
        self.assertNotIn("obstacles", native["board"])

        definitions = {item["name"]: item for item in catalog["buildings"] + catalog["traps"]}
        source_items = plan["project"]["boards"][0]["items"]
        exported_items = native["board"]["items"]
        self.assertEqual(len(source_items), 214)
        self.assertEqual(len(exported_items), len(source_items))

        occupied = set()
        terrain_conflicts = 0
        for source, exported in zip(source_items, exported_items, strict=True):
            self.assertEqual(exported["key"], source["key"])
            self.assertEqual((exported["x"], exported["y"]), (source["x"], source["y"]))
            definition = definitions[source["key"]]
            self.assertEqual(exported["level"], min(definition["maxLevel"], 5))
            for y in range(exported["y"], exported["y"] + definition["height"]):
                for x in range(exported["x"], exported["x"] + definition["width"]):
                    self.assertTrue(0 <= x < 50 and 0 <= y < 50)
                    cell = (x, y)
                    self.assertNotIn(cell, occupied)
                    occupied.add(cell)
                    if topology["map"]["cells"][y][x] != "grass":
                        terrain_conflicts += 1
        self.assertEqual(terrain_conflicts, 11)


if __name__ == "__main__":
    unittest.main()
