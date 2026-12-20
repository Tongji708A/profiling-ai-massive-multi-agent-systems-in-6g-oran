# SPDX-License-Identifier: Apache-2.0
import unittest,json
from afs_edge import envelope,execute,submit,unpack,wait_for_fill,history,restore
from afs_edge.runtime import Runner
from afsc import Edge,Client,pack,ProtocolError
dag={'extract':[],'adjust':['extract']}
steps=[('extract','n'),('adjust','3')]
def frame(i=0,*,roles=dag,path=steps):
    return envelope('w'+str(i),'[[0,100,2]]',roles,path,cohort='shared',extent=2)
def calc(c):
    if not c.parents:return '100'
    return str(int(c.parents[0][1])-int(c.delta))
def runner(f=lambda batch:['100']*len(batch)):
    return Runner(f,calc,allowed=dag)
class TestEdge(unittest.TestCase):
    def test_exact_recovery(self):
        p=pack([[i,i%255,i%4] for i in range(1500)]).decode()
        for x in (p,'[[0,1, 2]]','[[1,2,3]]','text','{}','[[0,300,1]]','[[0,true,1]]'):
            self.assertEqual(x,restore(history(x,True)))
        self.assertEqual(history(p,True)['codec'],'indexed-u8x2')
    def test_parity(self):
        e=Edge(calc)
        with Client(e.exchange,'r',dag,'[]') as c:
            out={n:c.step(n,d) for n,d in steps}
        x=submit(lambda b:execute(e,b),'r','[]',dag,steps)
        self.assertEqual(x['outputs'],out)
        self.assertEqual(x['versions'],{'extract':3,'adjust':5})
        self.assertFalse(any(e.usage().values()))
    def test_fork_join(self):
        dag1={'x':[],'y':['x'],'z':['x'],'j':['y','z']}
        y=json.loads(execute(Edge(calc),frame(roles=dag1,path=[(k,'1') for k in dag1])))
        self.assertEqual(y['outputs']['j'],'98')
        self.assertEqual(y['versions']['j'],9)
    def test_reject(self):
        obj=json.loads(frame());obj['sha256']='bad'
        with self.assertRaises(ProtocolError):unpack(pack(obj))
        with self.assertRaises(ProtocolError):frame(path=steps[::-1])
        with self.assertRaises(ProtocolError):frame(path=steps[:1])
    def test_batch(self):
        r=runner(); replies=list(map(json.loads,r.batch([frame(),frame(1)])))
        self.assertEqual([x['outputs']['adjust'] for x in replies],['97','97'])
        self.assertFalse(any(r.edge.usage().values()))
    def test_admission(self):
        r=runner()
        for xs in ([frame(),frame()],[frame(),frame(1,roles={'x':[]},path=[('x','')])]):
            with self.assertRaises(ProtocolError):r.batch(xs)
            self.assertFalse(any(r.edge.usage().values()))
    def test_failing_model(self):
        r=runner(lambda batch:[])
        with self.assertRaises(ProtocolError):r.batch([frame(),frame(1)])
        self.assertFalse(any(r.edge.usage().values()))
    def test_partial_groups(self):
        self.assertEqual(wait_for_fill(4,0,remaining=4),0)
        self.assertAlmostEqual(wait_for_fill(1,.012),.053)
        self.assertEqual(wait_for_fill(8,.001),0)
        self.assertEqual(wait_for_fill(1,.080),0)
    def test_memory(self):
        r=Runner(lambda b: [],calc,allowed=dag,host_bytes=1)
        with self.assertRaises(ProtocolError):r.batch([frame()])
        self.assertFalse(any(r.edge.usage().values()))
