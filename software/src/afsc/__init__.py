# SPDX-License-Identifier: Apache-2.0
"""AFS-C/1: a minimal, transport-independent reference for a trusted serving process."""
from __future__ import annotations
from dataclasses import dataclass, field
import hashlib
import json
import math
from threading import RLock
from time import monotonic
from typing import Callable, Mapping

__version__ = '0.1.0'
SCHEMA = 'afsc/1'


def pack(message):
    """Canonical JSON. Count len(pack(request)) for application payload bytes."""
    return json.dumps(message, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(',', ':')).encode('utf8')


class ProtocolError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def check(ok, code='invalid_request'):
    if not ok:
        raise ProtocolError(code)


def text(x):
    return isinstance(x, str) and 0 < len(x) <= 128


def size(x):
    return len(x.encode('utf8'))


def nat(x):
    return type(x) is int and x >= 0


def graph(value):
    check(isinstance(value, dict) and 0 < len(value) <= 256, 'graph')
    for name, deps in value.items():
        check(text(name) and isinstance(deps, list) and all(text(x) and x in value for x in deps)
              and len(set(deps)) == len(deps), 'graph')
    check(sum(not deps for deps in value.values()) == 1, 'root')
    seen = set()
    while len(seen) < len(value):
        ready = [k for k, v in value.items() if k not in seen and set(v) <= seen]
        check(ready, 'cycle')
        seen.update(ready)
    return {k:tuple(v) for k,v in value.items()}


@dataclass(frozen=True)
class Call:
    workflow: str
    role: str
    prefix: str
    history: tuple
    delta: str
    parents: tuple
    key: str
    pinned: bool

    def prompt(self):
        """Stable serialization of the root and all committed roles in commit order."""
        return pack([self.prefix, self.history, [self.role, self.delta]]).decode('utf8')


@dataclass
class Session:
    prefix: str
    deps: dict
    key: str
    deadline: float
    host_bytes: int
    wants_pin: bool
    version: int = 1
    outputs: dict = field(default_factory=dict)
    history: list = field(default_factory=list)


class Edge:
    """One serial, single-writer reference coordinator. No automatic background tasks.

    model(call) returns a string. Optional on_release(key) drops a backing cache when
    the last pin owner exits. Pin bytes describe the backing cache, not Python RSS.
    Use process-local deployment or an authenticated adapter in a trusted environment.
    """
    def __init__(self, model: Callable[[Call],str], *, namespace='demo', host_bytes=2**20,
                 gpu_bytes=0, pin_fraction=0.8, clock=monotonic, on_release=None):
        check(text(namespace) and nat(host_bytes) and nat(gpu_bytes) and
              0 <= pin_fraction <= 1 and callable(model))
        self.model = model
        self.namespace = namespace
        self.host_limit = host_bytes
        self.limit = int(gpu_bytes*pin_fraction)
        self.clock = clock
        self.on_release = on_release
        self.lock = RLock()
        self.sessions = {}
        self.pins = {}
        self.owners = {}
        self.host = 0

    def _unpin(self, sid, session):
        if not session.wants_pin:
            return
        session.wants_pin = False
        key = session.key
        self.owners[key].remove(sid)
        if not self.owners[key]:
            del self.owners[key], self.pins[key]
            if self.on_release is not None:
                self.on_release(key)

    def _drop(self, sid):
        s = self.sessions.pop(sid)
        self.host -= s.host_bytes
        self._unpin(sid,s)

    def reap(self):
        with self.lock:
            now = self.clock()
            ids = [k for k,s in self.sessions.items() if s.deadline <= now]
            for sid in ids:
                self._drop(sid)
            return len(ids)

    def usage(self):
        with self.lock:
            return dict(sessions=len(self.sessions),host_bytes=self.host,
                        pin_bytes=sum(self.pins.values()), owners=sum(map(len,self.owners.values())))

    def materialize(self, sid, actual_bytes):
        """Convert a reservation before installing tensors. False means use host state."""
        with self.lock:
            check(nat(actual_bytes) and actual_bytes > 0)
            check(sid in self.sessions,'unknown_workflow')
            s = self.sessions[sid]
            if not s.wants_pin:
                return False
            new = max(self.pins[s.key],actual_bytes)
            if sum(self.pins.values())-self.pins[s.key]+new > self.limit:
                self._unpin(sid,s)
                return False
            self.pins[s.key] = new
            return True

    def _open(self,sid,msg):
        check(sid not in self.sessions,'duplicate')
        prefix = msg.get('prefix')
        ttl = msg.get('ttl_ms',30000)
        cost = msg.get('kv_bytes',0)
        check(isinstance(prefix,str) and nat(cost) and nat(ttl) and 0 < ttl <= 86400000)
        deps = graph(msg.get('dag'))
        n = size(prefix)
        check(n+self.host <= self.host_limit,'host_full')
        key = hashlib.sha256(pack([self.namespace,prefix])).hexdigest()
        new = max(cost,self.pins.get(key,0))
        pinned = bool(cost and sum(self.pins.values())+new-self.pins.get(key,0) <= self.limit)
        if pinned:
            self.pins[key] = new
            self.owners.setdefault(key,set()).add(sid)
        self.sessions[sid] = Session(prefix,deps,key,self.clock()+ttl/1000,n,pinned)
        self.host += n
        return dict(version=1,prefix_ref=key,pinned=pinned)

    def _step(self,sid,s,msg):
        role = msg.get('role')
        delta = msg.get('delta')
        check(text(role) and role in s.deps and isinstance(delta,str),'role')
        check(role not in s.outputs,'duplicate')
        deps = s.deps[role]
        check(all(parent in s.outputs for parent in deps),'wait_for_parents')
        expected = {parent:s.outputs[parent][0] for parent in deps}
        given = msg.get('parents')
        if not (msg.get('prefix_ref') == s.key and isinstance(given,dict)
                and all(nat(v) for v in given.values()) and given == expected
                and nat(msg.get('base')) and msg['base'] == max(expected.values(),default=1)):
            self._drop(sid)
            raise ProtocolError('stale_base')
        try:
            check(self.host+size(delta) <= self.host_limit,'host_full')
            call = Call(sid,role,s.prefix,tuple(s.history),delta,
                        tuple((d,s.outputs[d][1]) for d in deps),s.key,s.wants_pin)
            answer = self.model(call)
            check(isinstance(answer,str),'model_output')
            charge = size(delta)+size(answer)
            check(self.clock()<s.deadline,'expired')
            check(self.host+charge<=self.host_limit,'host_full')
        except Exception:
            self._drop(sid)
            raise
        self.host += charge
        s.host_bytes += charge
        s.history.append((role,delta,answer))
        s.version += 2
        s.outputs[role] = (s.version,answer)
        return dict(version=s.version,output=answer,done=len(s.outputs)==len(s.deps))

    def dispatch(self,msg):
        """Admit, append one role atomically, or release. Parent versions are explicit."""
        with self.lock:
            self.reap()
            check(isinstance(msg,dict) and msg.get('schema')==SCHEMA,'schema')
            sid,op = msg.get('id'),msg.get('op')
            check(text(sid))
            if op=='open':
                return self._open(sid,msg)
            check(sid in self.sessions,'unknown_workflow')
            s = self.sessions[sid]
            if op=='close':
                self._drop(sid)
                return dict(closed=True)
            check(op=='step')
            return self._step(sid,s,msg)

    def exchange(self,raw):
        """UTF-8 JSON bytes -> UTF-8 JSON bytes. Application errors are data."""
        try:
            check(isinstance(raw,bytes) and len(raw)<=4*1024*1024,'frame')
            msg=json.loads(raw.decode('utf8'))
            return pack(dict(ok=True,**self.dispatch(msg)))
        except ProtocolError as e:
            return pack(dict(ok=False,error=e.code))
        except (UnicodeError,json.JSONDecodeError,RecursionError):
            return pack(dict(ok=False,error='json'))
        except Exception:
            return pack(dict(ok=False,error='backend'))


class Client:
    """One client per workflow. Pass any synchronous bytes-to-bytes transport."""
    def __init__(self,exchange,workflow,dag,prefix,*,kv_bytes=0,ttl_ms=30000):
        self.exchange=exchange
        self.workflow=workflow
        self.bytes_up=0
        self.deps=graph(dag)
        self.versions={}
        self.closed=False
        result=self.send('open',dag=dag,prefix=prefix,kv_bytes=kv_bytes,ttl_ms=ttl_ms)
        self.key,self.pinned=result['prefix_ref'],result['pinned']

    def send(self,op,**values):
        raw=pack(dict(schema=SCHEMA,id=self.workflow,op=op,**values))
        self.bytes_up+=len(raw)
        result=json.loads(self.exchange(raw))
        if not result['ok']:
            raise ProtocolError(result['error'])
        return result

    def step(self,role,delta):
        check(not self.closed and role in self.deps,'role')
        check(all(d in self.versions for d in self.deps[role]),'wait_for_parents')
        pts={d:self.versions[d] for d in self.deps[role]}
        result=self.send('step',role=role,delta=delta,base=max(pts.values(),default=1),
                         parents=pts,prefix_ref=self.key)
        self.versions[role]=result['version']
        return result['output']

    def close(self):
        if not self.closed:
            try:
                self.send('close')
            except ProtocolError as e:
                if e.code!='unknown_workflow':
                    raise
            self.closed=True

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        self.close()


def rebuild(prefix_tokens, prefill_ms_per_token, slowdown, kv_bytes, mb_per_ms,
            visible=1., wait_ms=0.):
    """True if the estimated exposed copy time exceeds incremental prefill time."""
    check(all(isinstance(z,(int,float)) and math.isfinite(z) for z in
              (prefix_tokens,prefill_ms_per_token,slowdown,kv_bytes,mb_per_ms,visible,wait_ms)))
    check(prefix_tokens>=0 and prefill_ms_per_token>=0 and slowdown>=1 and
          kv_bytes>=0 and mb_per_ms>0 and 0<visible<=1 and wait_ms>=0)
    return wait_ms+visible*kv_bytes/1e6/mb_per_ms > prefix_tokens*prefill_ms_per_token*slowdown
