# SPDX-License-Identifier: Apache-2.0
"""AFS Edge. Submit a closed subgraph, execute its versioned steps on one edge.
Only operators already defined by the edge callback are used. No code is sent.
"""
from __future__ import annotations
import json,base64,hashlib
from afsc import graph,pack,Client,ProtocolError,check,text
__version__='0.4.0'
def history(prefix,columns):
    doc={'codec':'utf8','body':prefix}
    if not columns:return doc
    try: rows=json.loads(prefix)
    except (ValueError,RecursionError):return doc
    if not (isinstance(rows,list) and 1<=len(rows)<=4096 and
        all(type(r)==list and len(r)==3 and all(type(t)==int for t in r)
            and r[0]==i and 0<=r[1]<256 and 0<=r[2]<256 for i,r in enumerate(rows))
        and pack(rows).decode()==prefix):return doc
    body=base64.b64encode(bytes(r[j] for j in (1,2) for r in rows)).decode()
    new={'codec':'indexed-u8x2','body':body}
    return new if len(pack(new))<len(pack(doc)) else doc
def restore(h):
    check(type(h)==dict and set(h)=={'codec','body'} and type(h['body'])==str)
    if h['codec']=='utf8':return h['body']
    check(h['codec']=='indexed-u8x2' and len(h['body'])<=10924,'codec')
    raw=base64.b64decode(h['body'],validate=True)
    n=len(raw)//2
    check(0<n<=4096 and n*2==len(raw),'columns')
    return pack([[j,raw[j],raw[n+j]] for j in range(n)]).decode()
def envelope(workflow,prefix,dag,steps,*,columns=True,cohort='one',extent=1):
    """steps is an ordered list of (role, instruction) pairs. Keep adaptive UI turns on afsc.Client."""
    check(isinstance(prefix,str),'prefix')
    raw=pack(dict(schema='afs-plan/1',op='run',id=workflow,dag=dag,steps=steps,
            history=history(prefix,columns),sha256=hashlib.sha256(prefix.encode()).hexdigest(),
            cohort=cohort,extent=extent))
    unpack(raw)
    return raw
def unpack(raw):
    check(type(raw)==bytes and len(raw)<=65536,'frame')
    m=json.loads(raw)
    check(type(m)==dict and m.get('schema')=='afs-plan/1' and m.get('op')=='run','schema')
    check(text(m.get('id')) and text(m.get('cohort')) and type(m.get('extent'))==int and 1<=m['extent']<=256)
    dag=graph(m.get('dag'));seen=set()
    check(type(m.get('steps'))==list and len(m['steps'])==len(dag),'steps')
    for x in m['steps']:
        check(type(x)==list and len(x)==2 and text(x[0]) and type(x[1])==str)
        r=x[0]
        check(r in dag and r not in seen and set(dag[r])<=seen,'order')
        seen.add(r)
    prefix=restore(m['history'])
    check(hashlib.sha256(prefix.encode()).hexdigest()==m['sha256'],'digest')
    return m,prefix
def execute(edge,raw):
    m,prefix=unpack(raw)
    with Client(edge.exchange,m['id'],m['dag'],prefix,ttl_ms=10500) as c:
        values={role:c.step(role,delta) for role,delta in m['steps']}
        response=dict(ok=True,id=m['id'],prefix_ref=c.key,outputs=values,versions=c.versions)
    return pack(dict(**response,closed=c.closed))
def submit(exchange,workflow,prefix,dag,steps,**opts):
    response=json.loads(exchange(envelope(workflow,prefix,dag,steps,**opts)))
    check(response['ok'] and response['closed'] and response['id']==workflow,'reply')
    check(set(response['outputs'])==set(dag)==set(response['versions']),'incomplete')
    return response

def wait_for_fill(ready,age,*,width=8,remaining=8,budget=.065):
    """Return the maximum additional wait for a ready GPU group.
    Check after each arrival, flush at target, and never extend the oldest request's budget.
    """
    if min(width,remaining,ready)<1 or age<0 or budget<0:raise ValueError('invalid group')
    return 0. if ready>=min(width,remaining) else max(0.,budget-age)
