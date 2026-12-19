# SPDX-License-Identifier: Apache-2.0
"""Bring your own operators. Use the local service first, then supply a transport."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from afs_split import Operators, EdgeService, Session


def normalize(line):
    return line.strip().lower()


def encode_observation(line):
    return line.partition("=")[2]


def assemble(prefix, history):
    return prefix + ":" + ",".join(history)


def infer(prompt):
    # This deterministic callback is the seam for a local model or tool.
    equipment, values = prompt.split(":")
    return equipment + (" inspect" if values.endswith("high,high") else " monitor")


def make_operators():
    return Operators(normalize, encode_observation, assemble, infer)


def main():
    ops = make_operators()
    edge = EdgeService(ops)
    # The caller owns the policy. A new observation can arrive between calls.
    with Session("C", ops, edge.exchange, "workorder-4", "pump", max_turns=3) as agent:
        answers = [agent.observe(x) for x in ("A=normal", "A=high", "A=high")]
    if answers != ["pump monitor", "pump monitor", "pump inspect"]:
        raise RuntimeError("Unexpected action")
    print(answers, agent.traffic.operations)


if __name__ == "__main__":
    main()
