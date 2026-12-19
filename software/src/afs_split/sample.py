# SPDX-License-Identifier: Apache-2.0
"""A deterministic, model-free application used to check placement semantics."""
from __future__ import annotations

from dataclasses import asdict
import json
import subprocess
import sys

from afsc import pack
from .engine import CUTS, EdgeService, Operators, Session


def make_operators():
    def perceive(raw):
        # Filter diagnostics at the perception stage.
        row = json.loads(raw)
        return json.dumps({"tag": row["id"], "value": row["reading"]}, sort_keys=True)

    def tokenize(feature):
        return str(int(json.loads(feature)["value"]))

    def assemble(prefix, tokens):
        return json.dumps([int(prefix), [int(x) for x in tokens]])

    def infer(prompt):
        # Require two successive high readings before issuing an inspection.
        threshold, values = json.loads(prompt)
        if values[-1] <= threshold:
            return "normal"
        if len(values) > 1 and values[-2] > threshold:
            return "inspect"
        return "sample_again"

    return Operators(perceive, tokenize, assemble, infer)


def worker():
    service = EdgeService(make_operators())
    for line in sys.stdin.buffer:
        request = line.rstrip(b"\r\n")
        reply = service.exchange(request)
        sys.stdout.buffer.write(reply + b"\n")
        sys.stdout.buffer.flush()
    if any(service.sessions.usage().values()):
        raise RuntimeError("Worker still owns session state")


class Pipe:
    """For the local example only. No socket, user account or shared file."""

    def __init__(self, *args):
        self.args = args or ("_worker",)

    def __enter__(self):
        cmd = [sys.executable, "-B", "-u", "-m", "afs_split", *self.args]
        self.child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        return self

    def __call__(self, data):
        self.child.stdin.write(data + b"\n")
        self.child.stdin.flush()
        reply = self.child.stdout.readline()
        if not reply:
            raise RuntimeError("Worker stopped before sending a reply")
        return reply.rstrip(b"\r\n")

    def __exit__(self, *exc):
        self.child.stdin.close()
        self.child.stdout.close()
        try:
            code = self.child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.child.kill()
            self.child.wait()
            raise
        if code and exc[0] is None:
            raise RuntimeError("Edge worker reported an error")


def sample(index, reading):
    return pack({"id": "pump-07", "seq": index, "reading": reading,
                 "trace": "0123456789ABCDEF" * 64}).decode("utf8")


def dispatch(cut, transport=None):
    """Turn 3 is chosen in response to the turn-2 action."""
    session = Session(cut, make_operators(), transport, "field-" + cut, "70", max_turns=4)
    with session:
        observations, answers = [], []
        for i in range(4):
            if i == 2:
                value = 76 if answers[-1] == "sample_again" else 65
            else:
                value = {0: 63, 1: 73, 3: 64}[i]
            observations.append(value)
            answers.append(session.observe(sample(i, value)))
    return dict(cut=cut, readings=observations, answers=answers, **asdict(session.traffic))


def demo(cuts=CUTS):
    results = []
    for cut in cuts:
        if cut == "E":
            result = dispatch(cut)
        else:
            with Pipe() as link:
                result = dispatch(cut, link)
        if result["answers"] != ["normal", "sample_again", "inspect", "normal"]:
            raise RuntimeError("Action mismatch on " + cut)
        results.append(result)
    return results
