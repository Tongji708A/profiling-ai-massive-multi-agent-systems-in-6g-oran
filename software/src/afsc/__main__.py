# SPDX-License-Identifier: Apache-2.0
"""Local JSON Lines worker with a deterministic example backend."""
from . import Edge,Client,pack
import argparse, json, hashlib,sys

def digest(call):
    return hashlib.sha256(call.prompt().encode()).hexdigest()[:16]

def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stdio',action='store_true',help='Read one UTF-8 JSON frame per line')
    p.add_argument('--trace',action='store_true',help='Print all example request and reply frames')
    args=p.parse_args()
    server=Edge(digest,namespace='demo:v1',gpu_bytes=4096)
    if args.stdio:
        for raw in sys.stdin.buffer:
            sys.stdout.buffer.write(server.exchange(raw)+b'\n')
            sys.stdout.buffer.flush()
        return
    def exchange(raw):
        reply=server.exchange(raw)
        if args.trace: print(json.dumps({'request':json.loads(raw),'reply':json.loads(reply)}))
        return reply
    dag={'root':[],'radio':['root'],'compute':['root'],'join':['radio','compute']}
    with Client(exchange,'example',dag,'Shared context. '*64,kv_bytes=1024) as client:
        for key in dag:
            value=client.step(key,'Run '+key)
    print(json.dumps(dict(answer=value,application_bytes=client.bytes_up,versions=client.versions,after_close=server.usage())))
if __name__=='__main__':run()
