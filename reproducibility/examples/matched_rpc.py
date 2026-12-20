# SPDX-License-Identifier: Apache-2.0
"""Two-process, offline demonstration of placing an inventory decision.

Python 3.10+ only. The callbacks are intentionally deterministic. This measures
logical requests and checks results, without claiming latency or model gains.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))

from afsc import Client, Edge, pack
from afs_edge import submit
from afs_edge.runtime import Runner

# Step 2 depends on the live output of step 1.
GRAPH = {"lookup": [], "subtract_reserved": ["lookup"]}
STOCK = {"sensor": 14, "cable": 8}
RESERVED = {"sensor": 3, "cable": 2}


def lookup(item: str) -> str:
    """Replace with a read-only catalog lookup or batched inference."""
    return str(STOCK[item])


def available(on_hand: str, reserved: str) -> str:
    return str(int(on_hand) - int(reserved))


def dependent(call):
    return available(dict(call.parents)["lookup"], call.delta)


def single_step(call):
    return lookup(call.delta) if call.role == "lookup" else dependent(call)


def serve():
    """Receive newline-delimited JSON frames on a private local pipe."""
    stateful = Edge(single_step)
    delegated = Runner(
        lambda batch: [lookup(root.instruction) for root in batch],
        dependent,
        allowed=GRAPH,
    )
    for packet in sys.stdin.buffer:
        raw = packet.rstrip(b"\r\n")
        req = json.loads(raw)
        if req["schema"] == "afsc/1":
            reply = stateful.exchange(raw)
        elif req["schema"] == "afs-plan/1":
            reply = delegated.exchange(raw)
        elif req["schema"] == "compound-rpc":
            # The ordinary RPC gets the same input and combines the same steps.
            value = available(lookup(req["item"]), req["reserved"])
            reply = pack({"output": value})
        else:
            raise ValueError("Unexpected demo message")
        sys.stdout.buffer.write(reply + b"\n")
        sys.stdout.buffer.flush()
    if any(stateful.usage().values()) or any(delegated.edge.usage().values()):
        raise RuntimeError("The demo left a session open")


class Transport:
    """Each call sends one request and waits for one reply."""
    def __init__(self, child):
        self.child = child
        self.operations = []

    def __call__(self, raw: bytes) -> bytes:
        frame = json.loads(raw)
        self.operations.append(frame.get("op", frame["schema"]))
        self.child.stdin.write(raw + b"\n")
        self.child.stdin.flush()
        response = self.child.stdout.readline()
        if not response:
            raise RuntimeError("Edge worker exited before replying")
        return response.rstrip(b"\r\n")


def compare(transport, item):
    prefix = "Inventory snapshot 1"
    reserved = str(RESERVED[item])
    steps = [("lookup", item), ("subtract_reserved", reserved)]

    first = len(transport.operations)
    with Client(transport, "stepwise-" + item, GRAPH, prefix) as client:
        for name, delta in steps:
            result = client.step(name, delta)
    turn_ops = transport.operations[first:]

    first = len(transport.operations)
    combined = submit(transport, "delegated-" + item, prefix, GRAPH, steps)
    delegated_ops = transport.operations[first:]
    if not combined["closed"] or combined["versions"] != client.versions:
        raise RuntimeError("Session lifecycle check failed")

    first = len(transport.operations)
    control = json.loads(transport(pack({
        "schema": "compound-rpc", "prefix": prefix, "item": item, "reserved": reserved
    })))
    rpc_ops = transport.operations[first:]
    if result != combined["outputs"]["subtract_reserved"] or result != control["output"]:
        raise RuntimeError("Results diverged")
    if [len(turn_ops), len(delegated_ops), len(rpc_ops)] != [4, 1, 1]:
        raise RuntimeError("Unexpected request counts")
    return {
        "item": item,
        "available": int(result),
        "stepwise": turn_ops,
        "delegated": delegated_ops,
        "compound_rpc": rpc_ops,
        "versions": combined["versions"],
    }


def run(demand: int):
    with subprocess.Popen(
        [sys.executable, "-B", "-I", str(Path(__file__).resolve()), "--worker"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    ) as child:
        try:
            link = Transport(child)
            reference = compare(link, "sensor")
            if reference["available"] != 11:
                raise RuntimeError("Inventory mismatch")
            # While the item and snapshot are unchanged the device has all
            # inputs needed to evaluate a new demand. This is an app rule.
            before = len(link.operations)
            decision = {"requested": demand, "can_supply": demand <= reference["available"]}
            decision["extra_calls"] = len(link.operations) - before

            # A different item invalidates the earlier answer. Delegate again.
            second = submit(
                link, "new-item", "Inventory snapshot 1", GRAPH,
                [("lookup", "cable"), ("subtract_reserved", str(RESERVED["cable"]))],
            )
            next_item = {"item": "cable", "available": int(second["outputs"]["subtract_reserved"]),
                         "extra_calls": len(link.operations) - before}
            if next_item != {"item": "cable", "available": 6, "extra_calls": 1}:
                raise RuntimeError("Fresh item check failed")
        finally:
            child.stdin.close()
        if child.wait(timeout=15) != 0:
            raise RuntimeError("Edge lifecycle check failed")
    print(json.dumps({"same_task": reference, "new_demand": decision,
                      "new_item": next_item, "sessions_released": True}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--demand", type=int, default=12)
    args = parser.parse_args()
    if args.demand < 0:
        parser.error("Demand must be non-negative")
    if args.worker:
        serve()
    else:
        run(args.demand)
