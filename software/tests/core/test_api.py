# SPDX-License-Identifier: Apache-2.0
import json, subprocess, unittest, sys, threading
from concurrent.futures import ThreadPoolExecutor
from afsc import Edge,Client,ProtocolError,pack,rebuild,SCHEMA
from afsc.__main__ import digest
DAG={'root':[],'r':['root'],'c':['root'],'join':['r','c']}
def start(server, name='alpha', **kw):
    return Client(server.exchange,name,DAG,'边缘',**kw)

class TestAFSC(unittest.TestCase):
    def test_fork_join(self):
        calls=[]
        def echo(c):
            calls.append(c)
            return c.role.upper()
        e=Edge(echo)
        with start(e) as c:
            self.assertEqual(e.usage()['host_bytes'],6)
            for role in DAG:
                self.assertEqual(c.step(role,'请求'),role.upper())
            self.assertEqual(c.versions,dict(root=3,r=5,c=7,join=9))
            self.assertEqual(calls[2].parents,(('root','ROOT'),))
            self.assertEqual(calls[-1].parents,(('r','R'),('c','C')))
            self.assertEqual(len(calls[-1].history),3)
        self.assertFalse(any(e.usage().values()))

    def test_missing(self):
        e=Edge(digest)
        with start(e) as c:
            with self.assertRaisesRegex(ProtocolError,'wait_for_parents'):
                c.step('join','')
            c.step('root','')
            with self.assertRaisesRegex(ProtocolError,'duplicate'):
                c.step('root','')

    def test_stale_and_wrong_set_abort(self):
        for pts in [{'c':7},{'r':4,'c':7},{'r':5,'c':7}]:
            e=Edge(digest,gpu_bytes=200)
            with start(e,kv_bytes=80) as c:
                for node in ['root','r','c']:c.step(node,'')
                with self.assertRaisesRegex(ProtocolError,'stale_base'):
                    c.send('step',role='join',delta='',parents=pts,prefix_ref=c.key,
                           base=6 if pts.get('r')==5 else 7)
                self.assertFalse(any(e.usage().values()))

    def test_dedup_and_fallback(self):
        released=[]
        e=Edge(digest,gpu_bytes=100,on_release=released.append)
        a=start(e,'a',kv_bytes=80)
        b=start(e,'b',kv_bytes=80)
        self.assertTrue(a.pinned and b.pinned)
        self.assertEqual(e.usage()['pin_bytes'],80)
        with Client(e.exchange,'c',DAG,'other',kv_bytes=1) as c:
            self.assertFalse(c.pinned)
            self.assertTrue(c.step('root','hello'))
        a.close()
        self.assertEqual(released,[])
        b.close()
        self.assertEqual(released,[a.key])
        a.close()
        self.assertFalse(any(e.usage().values()))

    def test_recheck(self):
        e=Edge(digest,gpu_bytes=100)
        with start(e,'w',kv_bytes=40) as c:
            self.assertTrue(e.materialize('w',80))
            self.assertFalse(e.materialize('w',81))
            self.assertEqual(e.usage()['pin_bytes'],0)
            self.assertTrue(c.step('root','still works'))

    def test_host_atomic(self):
        e=Edge(digest,host_bytes=8)
        with start(e) as c:
            with self.assertRaisesRegex(ProtocolError,'host_full'):start(e,'b')
            self.assertEqual(e.usage()['host_bytes'],6)
            with self.assertRaisesRegex(ProtocolError,'host_full'):c.step('root','')
            self.assertFalse(any(e.usage().values()))

    def test_ttl(self):
        clock=[0.0]
        e=Edge(digest,clock=lambda:clock[0],gpu_bytes=100)
        with start(e,ttl_ms=1,kv_bytes=4):
            clock[0]=.001
            self.assertEqual(e.reap(),1)
            self.assertFalse(any(e.usage().values()))

    def test_invalid_graph(self):
        e=Edge(digest)
        for graph in [{'a':['a']},{'a':[],'b':['b']},{'a':[],'b':[]},{'a':['ghost']},{}]:
            with self.assertRaises(ProtocolError):
                Client(e.exchange,'a',graph,'abc')
        self.assertFalse(any(e.usage().values()))

    def test_errors(self):
        def fail(call):raise RuntimeError('backend-specific message')
        e=Edge(fail)
        with start(e) as c:
            with self.assertRaisesRegex(ProtocolError,'backend'):c.step('root','x')
        self.assertFalse(any(e.usage().values()))
        for payload in [b'{',b'[]',b'\xff',pack(dict(schema='bad'))]:
            self.assertFalse(json.loads(e.exchange(payload))['ok'])

    def test_concurrency(self):
        e=Edge(digest,gpu_bytes=100)
        barrier=threading.Barrier(10)
        def request(i):
            ctx=Client(e.exchange,str(i),DAG,str(i),kv_bytes=20)
            barrier.wait(timeout=10)
            with ctx as c:
                self.assertLessEqual(e.usage()['pin_bytes'],80)
                c.step('root','x')
            return ctx.pinned
        with ThreadPoolExecutor(10) as ex:
            self.assertEqual(sum(ex.map(request,range(10))),4)
        self.assertFalse(any(e.usage().values()))

    def test_json_pipe(self):
        raw=pack(dict(op='open',id='a',schema=SCHEMA,prefix='test',dag={'a':[]}))+b'\n'
        raw+=pack(dict(op='close',id='a',schema=SCHEMA))+b'\n'
        res=subprocess.run([sys.executable,'-m','afsc','--stdio'],input=raw,capture_output=True,check=True,timeout=15)
        ack,bye=map(json.loads,res.stdout.splitlines())
        self.assertTrue(ack['ok'] and bye['closed'])

    def test_reload(self):
        self.assertTrue(rebuild(1000,.02,1,100_000_000,2,1))
        self.assertFalse(rebuild(1000,.02,1,100_000_000,2,.25))
        self.assertFalse(rebuild(1000,.02,1,100_000_000,5))
        with self.assertRaises(ValueError):rebuild(1,1,1,1,0)

if __name__=='__main__':unittest.main()
