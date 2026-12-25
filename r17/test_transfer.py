from transfer import Transfer
import unittest
record=dict(verified=True,score=[3,100],source='human',default=False,style='sparky')
rows=[(0,1,[True,False],3,4,[True,True]),(0,1,[False,True],3,4)]
class Tests(unittest.TestCase):
    def test_mask_and_budget(self):
        m=Transfer()
        m.add(('district','board','cap5'),record,rows)
        demo=m.take()
        self.assertEqual(demo[0][2],[True,True])
        self.assertEqual(rows[0][2],[True,False])
        self.assertEqual(demo[1],rows[1])
        for _ in range(7):self.assertTrue(m.take())
        self.assertIsNone(m.take())
        self.assertEqual(m.special,8)
    def test_filter(self):
        m=Transfer()
        for bad in [dict(default=True),dict(source='mutation'),dict(verified=False),dict(score=[2,99]),dict(rejected=1),dict(style='archive')]:
            m.add((),record|bad,rows)
        m.add((),record,[(*rows[0][:5],[False,True])])
        self.assertIsNone(m.take())
    def test_bound(self):
        m=Transfer()
        for i in range(15):m.add((i,),record|dict(style='policy'),rows)
        self.assertEqual(len(m.pool),12)
        self.assertTrue(m.take())
        self.assertEqual(m.special,0)
