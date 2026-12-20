"""Common predeclared schedule, compact symbolic observations and deterministic planning."""
from collections import deque
from afsc import pack
import hashlib,json,zlib,base64
DIR=((1,0),(0,1),(-1,0),(0,-1))
ARMS='RKVMLA'
# For even k, rotating 0 1 -1 2 -2 3 gives a first-order balanced Latin square.
ROWS=[''.join(ARMS[(j+i)%6] for j in [0,1,-1,2,-2,3]) for i in range(6)]
SEEDS=range(2600,2624)
BUDGET=1000
LIMIT=96
TASKS=('moving','relay')
def schedule():
    for k in TASKS:
        for a in ROWS[0]:yield k,2500,a,True
    for i,seed in enumerate(SEEDS):
        for k in (TASKS if i%2==0 else TASKS[::-1]):
            for a in ROWS[(i+3*(k=='relay'))%6]:yield k,seed,a,False
def advance(pos,a):
    x,y,d=pos
    if a in (0,1):d=(d+(-1 if a==0 else 1))%4
    elif a==2:x+=DIR[d][0];y+=DIR[d][1]
    return [x,y,d]
def cell(p):return 16*p[1]+p[0]
def xy(c):return [c%16,c//16]
def route(layout,choice,mode,pose,balls):
    """BFS on currently observed cells. All arms commit exactly one action before sensing again."""
    size,shelves,keys=layout
    goal=xy(keys[choice][0])
    blocked=set(shelves)|set(balls)
    if mode!='goal':blocked.update(k[0] for k in keys)
    q=deque([(pose,[])])
    seen={tuple(pose)}
    while q:
        pos,steps=q.popleft()
        if mode=='goal' and pos[:2]==goal:return steps
        if mode!='goal' and advance(pos,2)[:2]==goal:return steps+[3 if mode=='pick' else 6]
        for act in [2,0,1]:
            p=advance(pos,act)
            if not (0<p[0]<size-1 and 0<p[1]<size-1):continue
            if cell(p) in blocked or tuple(p) in seen:continue
            seen.add(tuple(p));q.append((p,steps+[act]))
    return [0]  # turn to get another observation when temporarily trapped
def prompt(items,mission):
    labels='\n'.join(f'{i+1}. {k[1]} key' for i,k in enumerate(items))
    return 'Which item matches the color in the instruction?\nItems:\n'+labels+'\nInstruction: '+mission+'\nReturn only one item number.\nAnswer:'
def enc(raw):
    alt=b'Z'+base64.b64encode(zlib.compress(raw,1))
    return alt if len(alt)<len(raw) else raw
def digest(o):
    return hashlib.sha256(pack(o)).hexdigest()
def request(uid,arm,seq,obs,renew,choice):
    # R explicitly reuses the chosen target on the UE. No prior images, role history or model calls are replayed.
    m=dict(id=uid,arm=arm,rev=seq,op='plan',schema='move/1')
    if arm=='L':
        m.update(items=[[0,k[1]] for k in obs['map'][2]],mission=obs['mission'])
        return m
    if arm=='R' or seq==0:m['map']=obs['map']
    if renew:m['mission']=obs['mission']
    if arm=='R' and not renew:m['choice']=choice
    m.update(mode=obs['mode'],pose=obs['pose'],balls=obs['balls'])
    return m
def decide(m,layout,previous,identify):
    if 'mission' in m:
        idx=0 if m['mode']=='goal' else identify(layout[2],m['mission'])
    else:idx=m.get('choice',previous)
    if type(idx)!=int or not 0<=idx<len(layout[2]):raise ValueError('missing choice')
    return idx,route(layout,idx,m['mode'],m['pose'],m['balls'])
