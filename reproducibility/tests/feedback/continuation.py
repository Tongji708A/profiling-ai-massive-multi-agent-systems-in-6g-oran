"""One-writer adapter for an observed, bounded segment. Host session state, no KV claim."""
from afsc import Edge,Client,pack
from task import decide, digest, LIMIT
import json,time

class Store:
    def __init__(self,identify):
        self.identify=identify
        self.live={}
        self.edge=Edge(self._step,namespace='afs/feedback/1',host_bytes=8<<20)
        self.hits=self.hydrates=0
    def _step(self,c):
        event=json.loads(c.delta)
        prev=None if not c.parents else json.loads(c.parents[0][1])['index']
        choice,plan=decide(event,json.loads(c.prefix),prev,self.identify)
        return pack(dict(index=choice,path=plan)).decode()
    def discard(self,key):
        d=self.live.pop(key,None)
        if d and d['client']:d['client'].close()
    def expire(self,clock):
        for key,d in list(self.live.items()):
            if clock>d['expires']:self.discard(key)
    def __call__(self,m):
        tick=time.monotonic();self.expire(tick)
        uid=m['id'];arm=m['arm'];rev=m['rev']
        if type(rev)!=int or rev<0 or rev>LIMIT:raise ValueError('revision')
        if arm=='L':
            return dict(index=self.identify(m['items'],m['mission']),rev=rev+1)
        if arm=='R':
            idx,plan=decide(m,m['map'],None,self.identify)
            return dict(index=idx,path=plan,rev=rev+1)
        if arm not in 'KVMA':raise ValueError('arm')
        d=self.live.get(uid)
        if m['op']=='close':
            if d is None or d['rev']!=rev or arm!=d['arm']:raise ValueError('bad_close')
            self.discard(uid)
            return {'closed':True}
        if m['op']!='plan':raise ValueError('op')
        h=digest(m)
        if d:
            if d['arm']!=arm:raise ValueError('scope')
            if rev+1==d['rev'] and h==d['last']:return d['reply']
            if d['rev']!=rev or 'map' in m:raise ValueError('stale')
            self.hits+=1
        else:
            if rev or 'map' not in m or 'mission' not in m:raise ValueError('need_open')
            self.hydrates+=1
            c=None
            if arm in 'VA':
                dag={str(i):[str(i-1)] if i else [] for i in range(LIMIT)}
                c=Client(self.edge.exchange,uid,dag,pack(m['map']).decode(),ttl_ms=60000)
            d=self.live[uid]=dict(arm=arm,client=c,layout=m['map'],rev=0,prev=None,expires=tick+60)
        try:
            if d['client']:
                event={k:m[k] for k in ['pose','balls','mission','mode'] if k in m}
                reply=json.loads(d['client'].step(str(rev),pack(event).decode()))
            else:
                idx,plan=decide(m,d['layout'],d['prev'],self.identify)
                reply=dict(index=idx,path=plan)
            reply['rev']=rev+1
            d.update(prev=reply['index'],reply=reply,last=h,rev=rev+1)
            return reply
        except Exception:
            self.discard(uid);raise
    def usage(self):
        return dict(**self.edge.usage(),streams=len(self.live))
