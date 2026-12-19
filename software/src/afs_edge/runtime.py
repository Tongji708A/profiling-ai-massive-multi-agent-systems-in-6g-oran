# SPDX-License-Identifier: Apache-2.0
"""Local, trusted batch runner. Clients only send data and registered operator names."""
from contextlib import ExitStack
from dataclasses import dataclass
from threading import RLock
from afsc import Edge,Client,pack,check
from . import unpack,wait_for_fill
@dataclass(frozen=True)
class Root:
    workflow:str
    prefix:str
    role:str
    instruction:str

class Runner:
    """Run independent declared sessions. One writer, explicitly supplied backend.
    The callback receives homogeneous root roles and returns one string per root.
    A second callback computes each dependent role from versioned parent outputs.
    """
    def __init__(self,roots,step,*,allowed,width=8,budget_ms=65,namespace='afs-edge',host_bytes=8<<20):
        self.allowed=frozenset(allowed)
        if not self.allowed or not 1<=width<=256 or not 0<=budget_ms<=1000:raise ValueError('limits')
        self.width=width
        self.budget_ms=budget_ms
        self.roots=roots
        self.step=step
        self.prepared={}
        self.edge=Edge(self._invoke,namespace=namespace,host_bytes=host_bytes)
        self.lock=RLock()
    def _invoke(self,call):
        if call.parents:return self.step(call)
        role,instruction,answer=self.prepared.pop(call.workflow)
        check((call.role,call.delta)==(role,instruction),'root')
        return answer
    def batch(self,frames):
        with self.lock,ExitStack() as stack:
            check(0<len(frames)<=self.width,'width')
            decoded=[unpack(r) for r in frames]
            check(len({(m['cohort'],m['extent'],m['steps'][0][0]) for m,p in decoded})==1,'cohort')
            check(len(decoded)<=decoded[0][0]['extent'],'extent')
            sessions=[];inputs=[]
            stack.callback(self.prepared.clear)
            for m,p in decoded:
                check(set(m['dag'])<=self.allowed,'operator')
                c=stack.enter_context(Client(self.edge.exchange,m['id'],m['dag'],p))
                sessions.append((m,c))
                inputs.append(Root(m['id'],p,*m['steps'][0]))
            values=list(self.roots(inputs))
            check(len(values)==len(inputs) and all(type(x)==str for x in values),'root_count')
            self.prepared.update({i.workflow:(i.role,i.instruction,v) for i,v in zip(inputs,values)})
            answers=[]
            for m,c in sessions:
                vals={name:c.step(name,d) for name,d in m['steps']}
                c.close()
                answers.append(pack(dict(ok=True,id=m['id'],outputs=vals,versions=c.versions,
                                         prefix_ref=c.key,closed=c.closed)))
            return answers
    def exchange(self,frame):return self.batch([frame])[0]
    def wait_seconds(self,ready,age_seconds,remaining):
        return wait_for_fill(ready,age_seconds,width=self.width,remaining=remaining,budget=self.budget_ms/1000)
