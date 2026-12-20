# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from dataclasses import replace
from afsc import ProtocolError
from afs_split import CUTS, Session, Operators, EdgeService, Profile, Constraints, choose, rank
from afs_split.sample import make_operators, dispatch


class Placements(unittest.TestCase):
    @staticmethod
    def run_task(cut):
        calls = []
        def group(site):
            def step(k, result):
                calls.append((site, k))
                return result
            return Operators(lambda raw: step(1, raw[1:]),
                             lambda feat: step(2, feat.upper()),
                             lambda ctx, words: step(3, ctx + "".join(words)),
                             lambda prompt: step(4, prompt + "!"))
        edge = EdgeService(group("edge"))
        with Session(cut, group("ue"), edge.exchange, "s", "A", max_turns=1) as s:
            answer = s.observe("?b")
        return answer, calls, s.traffic

    def test_call_location(self):
        for i, cut in enumerate(CUTS):
            with self.subTest(cut=cut):
                val, sites, usage = self.run_task(cut)
                self.assertEqual(val, "AB!")
                self.assertEqual(sites, [("ue" if k <= i else "edge", k) for k in range(1, 5)])
                self.assertEqual(usage.exchanges, (1, 1, 3, 1, 0)[i])

    def test_equivalent_multi_turn_answers(self):
        for cut in CUTS:
            service = EdgeService(make_operators())
            x = dispatch(cut, service.exchange)
            self.assertEqual(x["answers"], ["normal", "sample_again", "inspect", "normal"])
            self.assertFalse(any(service.sessions.usage().values()))

    def test_local_never_transmits(self):
        def forbidden(raw):
            self.fail("Unexpected transport call")
        self.assertEqual(dispatch("E", forbidden)["request_bytes"], 0)

    def test_c_prefix_once_and_early_close(self):
        edge = EdgeService(make_operators())
        msg = []
        def transport(raw):
            msg.append(json.loads(raw))
            return edge.exchange(raw)
        with Session("C", make_operators(), transport, "prefix", "70", max_turns=5) as flow:
            flow.observe('{"id":"a","reading":80}')
            flow.observe('{"id":"a","reading":85}')
        self.assertEqual([i["op"] for i in msg], ["open", "step", "step", "close"])
        self.assertEqual([n["delta"] for n in msg[1:3]], ["80", "85"])
        self.assertEqual(sum("prefix" in e for e in msg), 1)
        self.assertEqual(flow.client.versions, {"0": 3, "1": 5})
        self.assertFalse(any(edge.sessions.usage().values()))

    def test_limits(self):
        with Session("E", make_operators(), None, "max", "70", max_turns=1) as c:
            c.observe('{"id":"pump","reading":1}')
            with self.assertRaises(RuntimeError):
                c.observe("{}")
        c.close()
        with self.assertRaises(RuntimeError):
            c.observe("{}")

    def test_exception_releases(self):
        ops = replace(make_operators(), infer=lambda p: 1)
        edge = EdgeService(ops)
        # A remote operator failure crosses the wire as the protocol's
        # 'backend' error. A local call still raises its native TypeError.
        with self.assertRaisesRegex(ProtocolError, "^backend$"):
            dispatch("C", edge.exchange)
        self.assertFalse(any(edge.sessions.usage().values()))
        with self.assertRaisesRegex(TypeError, "return a string"):
            with Session("E", ops, None, "local-fail", "70", max_turns=1) as flow:
                flow.observe('{"id":"pump","reading":70}')
        self.assertTrue(flow.closed)
        self.assertEqual(flow.turn, 0)

    def test_host_budget(self):
        edge = EdgeService(make_operators(), host_bytes=1)
        with self.assertRaises(ProtocolError):
            dispatch("C", edge.exchange)
        self.assertFalse(any(edge.sessions.usage().values()))

    def test_custom_unicode(self):
        f = Operators(str, str, lambda pre, ts: pre + "".join(ts), str)
        server = EdgeService(f)
        for c in CUTS:
            with Session(c, f, server.exchange, "工单", "项目", max_turns=2) as sess:
                self.assertEqual("项目甲", sess.observe("甲"))
                self.assertEqual("项目甲乙", sess.observe("乙"))

    def test_bad_configuration(self):
        for cut, limit in [("E", 0), ("C", True), ("B", 257), ("Z", 1)]:
            with self.assertRaises(ValueError):
                Session(cut, make_operators(), lambda x: x, "a", "70", max_turns=limit)
        with self.assertRaises(ValueError):
            Session("C", make_operators(), None, "a", "70", max_turns=3)


class Planning(unittest.TestCase):
    def setUp(self):
        self.s = Constraints(2, 8, 4, 64, 40)
        self.c = Profile("C", 1, 10, 20, 2, 1000, 1000)
        self.e = Profile("E", 20, 0, 50, 0, 0, 0)
        self.ps = [self.c, self.e]

    def test_units(self):
        row = rank(self.ps, self.s)[0]
        self.assertEqual([row.cut, row.compute_ms, row.rtt_cost_ms, row.upload_ms,
                          row.download_ms, row.total_ms], ["C", 11, 4, 1, 2, 18])

    def test_each_can_win(self):
        for cut in CUTS:
            choices = [Profile(c, 1 if c == cut else 99, 0, 1, int(c != "E"), 0, 0) for c in CUTS]
            self.assertEqual(choose(choices, self.s), cut)

    def test_policy(self):
        self.assertEqual(choose(self.ps, replace(self.s, allowed=["E"])), "E")
        self.assertEqual(choose(self.ps, replace(self.s, edge_available=False)), "E")
        self.assertEqual(choose(self.ps, replace(self.s, rtt_ms=50)), "E")
        self.assertEqual(choose(self.ps, replace(self.s, device_mib=20)), "C")

    def test_reject_and_explain(self):
        hard = replace(self.s, deadline_ms=5, device_mib=5)
        self.assertIsNone(choose(self.ps, hard))
        self.assertEqual(set(rank(self.ps, hard)[0].excluded), {"deadline", "device_memory"})
        self.assertIsNone(choose([], self.s))

    def test_tie_break(self):
        self.assertEqual(choose([self.e, self.c], replace(self.s, rtt_ms=3)), "C")

    def test_invalid(self):
        for opt in [dict(rtt_ms=-1), dict(device_mib=float("nan")), dict(uplink_mbps=0),
                    dict(deadline_ms=float("inf")), dict(allowed=["F"])]:
            with self.assertRaises(ValueError):
                replace(self.s, **opt)
        with self.assertRaises(ValueError):
            choose([self.c, self.c], self.s)
        with self.assertRaises(ValueError):
            replace(self.e, exchanges=2)
