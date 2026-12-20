# SPDX-License-Identifier: Apache-2.0
"""Five application-level placements. The user supplies pure, string-valued operators."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import json
from typing import Optional

from afsc import Call, Client, Edge, pack

CUTS = ("A", "B", "C", "D", "E")
Transport = Callable[[bytes], bytes]


@dataclass(frozen=True)
class Operators:
    """Each callback runs at the site selected for that function.

    assemble(prefix, tokens) receives one token string per observation in
    chronological order. No function implicitly reads the client's future data.
    """

    perceive: Callable[[str], str]
    tokenize: Callable[[str], str]
    assemble: Callable[[str, tuple[str, ...]], str]
    infer: Callable[[str], str]


def _text(value):
    if not isinstance(value, str):
        raise TypeError("Each operator must return a string")
    return value


def _chain(limit: int) -> dict[str, list[str]]:
    if type(limit) is not int or not 1 <= limit <= 256:
        raise ValueError("Set max_turns between 1 and 256")
    return {str(i): ([str(i-1)] if i else []) for i in range(limit)}


@dataclass
class Traffic:
    """Logical application frames. Transport and packet headers are excluded."""

    exchanges: int = 0
    request_bytes: int = 0
    reply_bytes: int = 0
    operations: list[str] = field(default_factory=list)

    def wrap(self, transport: Transport) -> Transport:
        def exchange(raw: bytes) -> bytes:
            message = json.loads(raw)
            self.operations.append(message["op"])
            self.exchanges += 1
            self.request_bytes += len(raw)
            reply = transport(raw)
            self.reply_bytes += len(reply)
            return reply
        return exchange


class EdgeService:
    """A/B/D perform one request at a time. C delegates state to afsc.Edge.

    The AFS-C tokenization location here is the UE. The measured manuscript
    text adapter can tokenize at the edge. No GPU cache is allocated here.
    """

    def __init__(self, ops: Operators, *, host_bytes: int = 8 << 20):
        self.ops = ops
        self.sessions = Edge(self._turn, namespace="afs-split", host_bytes=host_bytes)

    def _turn(self, call: Call) -> str:
        tokens = tuple(row[1] for row in call.history) + (call.delta,)
        return _text(self.ops.infer(_text(self.ops.assemble(call.prefix, tokens))))

    def exchange(self, raw: bytes) -> bytes:
        data = json.loads(raw)
        if data.get("schema") == "afsc/1":
            return self.sessions.exchange(raw)
        if data.get("schema") != "afs-replay/1":
            raise ValueError("Unexpected request schema")
        cut = data["op"]
        if cut == "D":
            prompt = _text(data["prompt"])
        elif cut in ("A", "B"):
            features = [_text(self.ops.perceive(x)) for x in data["items"]] if cut == "A" else data["items"]
            tokens = tuple(_text(self.ops.tokenize(x)) for x in features)
            prompt = _text(self.ops.assemble(data["prefix"], tokens))
        else:
            raise ValueError("Unsupported replay operation")
        return pack({"answer": _text(self.ops.infer(prompt))})


class Session:
    """Process new observations until closed. Choose the site once per session.

    Use a fresh workflow ID per concurrent session. A/B replay the observations
    or features because those edge calls deliberately do not hold history.
    C sends a single new token string on each step. D sends the assembled
    prompt. E executes on the client with zero edge traffic.
    """

    def __init__(self, cut: str, local: Operators, exchange: Optional[Transport],
                 workflow: str, prefix: str, *, max_turns: int, ttl_ms: int = 30000):
        if cut not in CUTS:
            raise ValueError("cut must be A, B, C, D or E")
        if cut != "E" and not callable(exchange):
            raise ValueError("A through D require a transport")
        self.cut, self.local, self.prefix = cut, local, _text(prefix)
        self.limit, self.turn, self.closed = max_turns, 0, False
        self.items: list[str] = []
        self.traffic = Traffic()
        graph = _chain(max_turns)
        self.send = None if cut == "E" else self.traffic.wrap(exchange)
        self.client = (Client(self.send, workflow, graph, prefix, ttl_ms=ttl_ms)
                       if cut == "C" else None)

    def observe(self, raw: str) -> str:
        if self.closed or self.turn >= self.limit:
            raise RuntimeError("Session closed or turn limit reached")
        item = _text(raw)
        if self.cut != "A":
            item = _text(self.local.perceive(item))
        if self.cut in ("C", "D", "E"):
            item = _text(self.local.tokenize(item))

        if self.cut == "C":
            answer = self.client.step(str(self.turn), item)
        else:
            pending = self.items + [item]
            if self.cut in ("A", "B"):
                query = {"prefix": self.prefix, "items": pending}
            else:
                prompt = _text(self.local.assemble(self.prefix, tuple(pending)))
                query = {"prompt": prompt}
            if self.cut == "E":
                answer = _text(self.local.infer(prompt))
            else:
                reply = self.send(pack(dict(query, schema="afs-replay/1", op=self.cut)))
                answer = _text(json.loads(reply)["answer"])
            self.items.append(item)
        self.turn += 1
        return answer

    def close(self) -> None:
        if not self.closed:
            try:
                if self.client is not None:
                    self.client.close()
            finally:
                self.items.clear()
                self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
