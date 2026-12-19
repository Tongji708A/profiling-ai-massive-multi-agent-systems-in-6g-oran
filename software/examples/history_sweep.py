# SPDX-License-Identifier: Apache-2.0
"""Compare application-layer bytes, not time. The cached RPC uses the same policy."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from afsc import pack
from afs_split import EdgeService, Operators, Session, Traffic


def assemble(prefix, tokens):
    return prefix + "|" + ",".join(tokens)


def evaluate(prompt):
    parts = prompt.split("|", 1)
    return str(sum(map(int, parts[1].split(","))) + len(parts[0]))


OPS = Operators(str, str, assemble, evaluate)


class CachedRPC:
    """Read-only, single serial client. Retain history and check turn order."""
    def __init__(self):
        self.prefix = None
        self.history = ()

    def exchange(self, raw):
        msg = json.loads(raw)
        op = msg["op"]
        if op == "open":
            self.prefix = msg["initial"]
            self.history = ()
            return pack({"ok": True})
        if op == "close":
            self.prefix = None
            self.history = ()
            return pack({"ok": True})
        if self.prefix is None or op != "step" or msg["i"] != len(self.history):
            raise ValueError("Out-of-order update")
        self.history += (msg["delta"],)
        return pack({"answer": evaluate(assemble(self.prefix, self.history))})


def test_case(size, turns):
    prefix = "z" * size
    updates = [str(i % 9 + 1) for i in range(turns)]
    charge, results = {}, {}
    for cut in ("C", "D"):
        edge = EdgeService(OPS)
        with Session(cut, OPS, edge.exchange, "history", prefix, max_turns=turns) as app:
            results[cut] = [app.observe(item) for item in updates]
        if any(edge.sessions.usage().values()):
            raise RuntimeError("Outstanding session")
        charge[cut] = app.traffic
    service = CachedRPC()
    bill = Traffic()
    send = bill.wrap(service.exchange)
    send(pack({"op": "open", "initial": prefix}))
    results["cached_rpc"] = [
        json.loads(send(pack({"op": "step", "i": i, "delta": item})))["answer"]
        for i, item in enumerate(updates)]
    send(pack({"op": "close"}))
    charge["cached_rpc"] = bill
    if not results["C"] == results["D"] == results["cached_rpc"]:
        raise RuntimeError("Different answers across placements")
    return {"prefix_bytes": size, "turns": turns,
            "traffic": {k: [v.exchanges, v.request_bytes, v.reply_bytes] for k, v in charge.items()},
            "last_answer": results["C"][-1]}


if __name__ == "__main__":
    print(json.dumps([test_case(n, d) for n in (16, 4096) for d in (4, 32)], indent=2))
