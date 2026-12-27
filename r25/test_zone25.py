import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("zone25", Path(__file__).resolve().parents[2]/"sim/zone.py")
zone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(zone)


class Zone25(unittest.TestCase):
    def setUp(self):
        self.cat = dict(deployAreas={"park": [48,25,5,4]},
                        modes={"capital": {"Wall": dict(group="wall", w=1, h=1),
                                           "House": dict(group="building", w=1,h=1)}},
                        terrainArt={1:dict(passable=False,jumpable=True,w=1,h=1)})
        self.board = dict(id="park", items=[], obstacles=[])

    def load(self, *rects):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"capital_districts"
            folder.mkdir()
            rows = [dict(raw_fields=dict(zip(("DeployArea"+k for k in ("X","Y","Width","Height")),r)))
                    for r in rects]
            (folder/"park.json").write_text(json.dumps(dict(identity=dict(name="park"),rows=rows)))
            return zone.with_deploy_areas(self.cat,Path(tmp))

    def test_disconnected_starts(self):
        cat = self.load((48,25,5,4),(),(48,13,2,4),(0,0,1,1))
        self.assertNotIn("deployRects",self.cat)
        self.board["items"] = [dict(key="Wall",x=x,y=y) for x in range(50) for y in (8,20,22)]
        cells = zone.reachable(cat,self.board)
        self.assertEqual(len(cells),46*50)
        self.assertIn((0,0),cells)
        self.assertIn((49,13),cells)
        self.assertNotIn((49,21),cells)
        self.assertNotIn((50,25),cells)

    def test_corner(self):
        self.board["items"] = [dict(key="Wall",x=1,y=0),dict(key="Wall",x=0,y=1)]
        self.assertIn((0,0),zone.reachable(self.cat,self.board))

    def test_transit(self):
        for terrain in (True,False):
            self.board["items"] = [dict(key="Wall",x=x,y=20) for x in range(50)]
            if terrain:
                self.board["items"].pop(25)
                self.board["obstacles"]=[dict(type=1,x=25,y=20)]
            else:
                self.board["obstacles"]=[]
            self.assertNotIn((0,0),zone.reachable(self.cat,self.board))
            cells=zone.reachable(self.cat,self.board,jumps=[(25*512+256,20*512+256,256)])
            self.assertIn((0,0),cells)
            self.assertNotIn((25,20),cells)
        self.assertIn((0,0),zone.reachable(self.cat,self.board,{25}))

    def test_margin(self):
        cat=self.load((48,25,5,4),(48,13,2,4))
        self.board["items"]=[dict(key="House",x=48,y=13)]
        cells=zone.reachable(cat,self.board)
        self.assertNotIn((48,13),cells)
        self.assertIn((49,13),cells)
        self.assertNotIn((49,12),cells)
        self.assertIn((49,12),zone.reachable(cat,self.board,{0}))

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            self.load((48,25,5,4),(48,13,2))
