# SPDX-License-Identifier: Apache-2.0
"""Contract checks for running other applications."""
from dataclasses import replace
import unittest

from afs_split import EdgeService, Operators, Session
from afs_split.replay import validate, ordinary_rpc, CachedRPC
from afsc import pack


class AdapterContract(unittest.TestCase):
    def setUp(self):
        self.ops = Operators(str, str, lambda pre, ts: pre + "".join(ts), str)

    def test_reject_invalid_trace(self):
        for case in [{}, {"observations": []}, {"observations": ["a"] * 257},
                     {"observations": [4]}, {"observations": ["a"], "expected": []},
                     {"observations": ["a"], "adapter": "unrequested.py"}]:
            with self.subTest(case=case), self.assertRaises(ValueError):
                validate({"prefix": "p", **case})
        validate({"prefix": "p", "observations": ["m"], "expected": ["pm"]})

    def test_cached_matches_versioned(self):
        edge = EdgeService(self.ops)
        rpc = CachedRPC(self.ops)
        inputs = ["1", "2", "三"]
        with Session("C", self.ops, edge.exchange, "same", "前", max_turns=3) as c:
            actions = [c.observe(item) for item in inputs]
        answers, bill = ordinary_rpc(self.ops, rpc.exchange, "前", inputs)
        self.assertEqual(actions, ["前1", "前12", "前12三"])
        self.assertEqual(answers, actions)
        self.assertEqual(c.traffic.operations, bill.operations)
        self.assertIsNone(rpc.prefix)
        self.assertFalse(any(edge.sessions.usage().values()))

    def test_out_of_order_rpc(self):
        rpc = CachedRPC(self.ops)
        rpc.exchange(pack(dict(op="open", initial="a")))
        with self.assertRaisesRegex(ValueError, "order"):
            rpc.exchange(pack(dict(op="step", i=1, delta="x")))
        self.assertEqual(rpc.history, ())
        rpc.exchange(pack(dict(op="close")))

    def test_cached_cleanup_on_failure(self):
        rpc = CachedRPC(self.ops)
        bad = replace(self.ops, tokenize=lambda s: int(s))
        with self.assertRaises(ValueError):
            ordinary_rpc(bad, rpc.exchange, "test", ["bad"])
        self.assertIsNone(rpc.prefix)
        self.assertEqual(rpc.history, ())

    def test_version_isolation(self):
        edge = EdgeService(self.ops)
        with Session("C", self.ops, edge.exchange, "a", "p", max_turns=2) as first:
            self.assertEqual(first.observe("1"), "p1")
            with Session("C", self.ops, edge.exchange, "b", "p", max_turns=2) as second:
                self.assertEqual(second.observe("X"), "pX")
                self.assertEqual(first.observe("2"), "p12")
                self.assertEqual(second.observe("Y"), "pXY")
        self.assertFalse(any(edge.sessions.usage().values()))
