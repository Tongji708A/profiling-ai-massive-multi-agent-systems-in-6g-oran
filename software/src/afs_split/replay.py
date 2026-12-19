# SPDX-License-Identifier: Apache-2.0
"""Run a trusted operator module on the same trace across alternative placements."""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
import sys
from time import perf_counter_ns

from afsc import pack
from .engine import CUTS, EdgeService, Operators, Session, Traffic
from .sample import Pipe

RPC = "cached-rpc"
METHODS = (*CUTS, RPC)


def load_ops(path: Path) -> Operators:
    """The caller explicitly supplies a trusted Python file, never code from a trace."""
    spec = importlib.util.spec_from_file_location("afs_user_task", path.resolve())
    if spec is None or spec.loader is None or not path.is_file():
        raise ValueError("Pass an existing .py adapter")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    ops = mod.make_operators()
    if not isinstance(ops, Operators):
        raise TypeError("make_operators() must return afs_split.Operators")
    return ops


def validate(data):
    if not isinstance(data, dict) or set(data) - {"prefix", "observations", "expected"}:
        raise ValueError("Use only prefix, observations and optional expected in a trace")
    if not isinstance(data.get("prefix"), str):
        raise ValueError("prefix must be a string")
    items = data.get("observations")
    if (not isinstance(items, list) or not 1 <= len(items) <= 256
            or any(not isinstance(x, str) for x in items)):
        raise ValueError("Supply 1 to 256 string observations")
    if "expected" in data:
        gold = data["expected"]
        if (not isinstance(gold, list) or len(gold) != len(items)
                or any(not isinstance(x, str) for x in gold)):
            raise ValueError("Supply one expected string per observation")


class CachedRPC:
    """An ordinary serial endpoint with per-client history and a sequence check."""
    def __init__(self, ops):
        self.ops = ops
        self.prefix = None
        self.history = ()

    def exchange(self, raw):
        msg = json.loads(raw)
        if msg["op"] == "open" and self.prefix is None:
            self.prefix = msg["initial"]
            return pack({"ok": True})
        if self.prefix is None:
            raise ValueError("Missing RPC session")
        if msg["op"] == "close":
            self.prefix, self.history = None, ()
            return pack({"ok": True})
        if msg["op"] != "step" or msg["i"] != len(self.history):
            raise ValueError("Out-of-order update")
        self.history += (msg["delta"],)
        answer = self.ops.infer(self.ops.assemble(self.prefix, self.history))
        if not isinstance(answer, str):
            raise TypeError("infer must return a string")
        return pack({"answer": answer})


def worker(path, method):
    ops = load_ops(Path(path))
    edge = CachedRPC(ops) if method == RPC else EdgeService(ops)
    sys.stdout.buffer.write(b"READY\n")
    sys.stdout.buffer.flush()
    for line in sys.stdin.buffer:
        sys.stdout.buffer.write(edge.exchange(line.rstrip(b"\r\n")) + b"\n")
        sys.stdout.buffer.flush()
    if method == RPC:
        if edge.prefix is not None:
            raise RuntimeError("RPC state left open")
    elif any(edge.sessions.usage().values()):
        raise RuntimeError("AFS state left open")


def ordinary_rpc(ops, pipe, prefix, items):
    traffic = Traffic()
    send = traffic.wrap(pipe)
    answers = []
    send(pack({"op": "open", "initial": prefix}))
    try:
        for i, raw in enumerate(items):
            delta = ops.tokenize(ops.perceive(raw))
            reply = send(pack({"op": "step", "i": i, "delta": delta}))
            answers.append(json.loads(reply)["answer"])
    finally:
        send(pack({"op": "close"}))
    return answers, traffic


def run_once(adapter, trace, method, timing=False):
    ops = load_ops(adapter)
    prefix, items = trace["prefix"], trace["observations"]
    channel = (nullcontext(None) if method == "E"
               else Pipe("_replay", str(adapter.resolve()), method))
    with channel as link:
        if link is not None and link.child.stdout.readline().strip() != b"READY":
            raise RuntimeError("Edge did not start. Send adapter logs to stderr.")
        start = perf_counter_ns()
        if method == RPC:
            answers, traffic = ordinary_rpc(ops, link, prefix, items)
        else:
            with Session(method, ops, link, "replay", prefix, max_turns=len(items)) as flow:
                answers = [flow.observe(x) for x in items]
            traffic = flow.traffic
        elapsed = (perf_counter_ns() - start) / 1e6
    result = dict(method=method, answers=answers, **asdict(traffic))
    if timing:
        result["local_session_wall_ms"] = elapsed
    return result


def replay(adapter, trace, methods=METHODS, *, timing=False):
    validate(trace)
    target = trace.get("expected")
    runs = []
    for method in methods:
        record = run_once(adapter, trace, method, timing)
        if target is None:
            target = record["answers"]
        for i, (want, actual) in enumerate(zip(target, record["answers"]), 1):
            if want != actual:
                raise ValueError(f"{method}: action mismatch at turn {i}")
        runs.append(record)
    return dict(turns=len(target), expected_supplied="expected" in trace,
                timing_scope="single-host session including pipe I/O" if timing else "disabled",
                runs=runs)
