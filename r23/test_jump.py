import unittest
import zone


class Zone(unittest.TestCase):
    def setUp(self):
        self.cat = dict(deployAreas={'test': (0, 25, 1, 1)}, terrainArt={},
                        modes=dict(capital={k: dict(group=k, w=1, h=1)
                                            for k in ('wall', 'hall')}))
        self.board = dict(id='test', items=[], obstacles=[])
        self.jump = (5*512+256, 25*512+256, 2048)

    def mask(self, *jumps):
        return zone.reachable(self.cat, self.board, jumps=jumps)

    def barrier(self, kind, x=5):
        for y in range(50):
            if kind == 'wall':
                self.board['items'].append(dict(key=kind, x=x, y=y))
            else:
                self.cat['terrainArt'][kind] = dict(w=1, h=1, passable=False,
                    jumpable=kind!='rock', water=kind=='water')
                self.board['obstacles'].append(dict(type=kind, x=x, y=y))

    def test_corridors(self):
        for kind in ('water','wall','bush'):
            with self.subTest(kind=kind):
                self.board.update(items=[], obstacles=[])
                self.barrier(kind)
                self.assertNotIn((6,25), self.mask())
                self.assertIn((6,25), self.mask(self.jump))
                self.assertNotIn((5,25), self.mask(self.jump))
                self.board['items'].append(dict(key='hall', x=9, y=25))
                self.assertNotIn((14,25), self.mask(self.jump))

    def test_adjacent_jumpable_water(self):
        self.barrier('water')
        self.barrier('water',6)
        self.assertIn((7,25), self.mask(self.jump))

    def test_rock(self):
        self.barrier('rock')
        self.assertNotIn((6,25), self.mask(self.jump))

    def test_radius(self):
        self.barrier('wall')
        x,y,r = self.jump
        self.assertNotIn((6,25), self.mask((x-r,y,r)))
        self.assertIn((6,25), self.mask((x-r+1,y,r)))
        self.barrier('wall',15)
        self.assertNotIn((16,25), self.mask(self.jump))
        self.assertIn((16,25), self.mask(self.jump,(x+5120,y,r)))
