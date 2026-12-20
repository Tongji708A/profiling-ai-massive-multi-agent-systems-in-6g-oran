"""No hardware required. Replayed protocol events are deliberately injected only here."""
import unittest,copy
from continuation import Store
from task import request
class Contract(unittest.TestCase):
    def setUp(self):
        self.calls=0
        def f(items,mission):
            self.calls+=1;return 0
        self.s=Store(f)
        self.o={'mode':'inspect','mission':'inspect the red key','pose':[1,1,0],'map':[8,[],[[21,'red'],[37,'green'],[53,'blue']]],'balls':[]}
    def frame(self,a='A',rev=0):
        return request('one',a,rev,self.o,not rev,0)
    def test_retry(self):
        for a in 'AKVM':
            self.setUp()
            m=self.frame(a);v=self.s(m)
            self.assertEqual(self.s(m),v)
            self.assertEqual(self.calls,1)
            with self.assertRaises(ValueError):self.s(dict(m,mode='pick'))
    def test_revision(self):
        for a in 'AKVM':
            self.setUp()
            m=self.frame(a);self.s(m)
            two=self.frame(a,1);self.s(two)
            for wrong in [m,self.frame(a,4),dict(two,pose=[1,1,1])]:
                with self.assertRaises(ValueError):self.s(wrong)
            self.assertEqual(self.calls,1)
    def test_invalidation(self):
        for a in 'AKVM':
            self.setUp();self.s(self.frame(a))
            with self.assertRaises(ValueError):self.s(dict(self.frame(a,1),map=[9,[],[]]))
            self.assertTrue(self.s(dict(arm=a,id='one',rev=1,op='close'))['closed'])
            self.assertFalse(any(self.s.usage().values()))
    def test_expiry(self):
        self.s(self.frame());self.s.expire(float('inf'))
        self.assertFalse(any(self.s.usage().values()))
        with self.assertRaises(ValueError):self.s(self.frame('A',1))
    def test_parent(self):
        self.s(self.frame());d=self.s.live['one']['client']
        self.assertEqual(d.versions['0'],3)
        self.s(self.frame('A',1));self.assertEqual(d.versions['1'],5)
        with self.assertRaises(ValueError):
            d.send('step',role='2',delta='{}',base=3,parents={'1':3},prefix_ref=d.key)
        self.assertFalse(any(self.s.edge.usage().values()))
    def test_future_instructions(self):
        for a in 'RKVMLA':
            self.assertNotIn('order',self.frame(a))
            self.assertNotIn('choice',self.frame(a))
if __name__=='__main__':unittest.main()
