# SPDX-License-Identifier: Apache-2.0
"""Offline software verification. Run from any directory with Python 3.10+."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HOME = Path(__file__).resolve().parent
ENV = {**os.environ, "PYTHONPATH": str(HOME / "src"), "PYTHONDONTWRITEBYTECODE": "1",
       "PYTHONUTF8": "1", "PYTHONNOUSERSITE": "1", "PIP_NO_INDEX": "1",
       "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_USER": "0", "PIP_CONFIG_FILE": os.devnull,
       "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
ENV.pop("PYTHONOPTIMIZE", None)


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(folder, *args, expected=0, timeout=180):
    flags = ["-B", "-S", "-X", "utf8"]
    proc = subprocess.run([sys.executable, *flags, *map(str, args)], cwd=folder,
                          env=ENV, capture_output=True, text=True,
                          encoding="utf8", errors="replace", timeout=timeout)
    if proc.returncode != expected:
        print(proc.stdout[-1800:], proc.stderr[-2200:], file=sys.stderr)
        raise RuntimeError(f"Exit {proc.returncode} from {args[0]}")
    return proc


def main():
    check(__debug__ and sys.version_info >= (3, 10), "Use Python 3.10+ without -O")
    for group in ("core", "sdk", "placement"):
        result = run(HOME, "-m", "unittest", "discover", "-s", "tests/" + group, "-v")
        check(re.search(r"Ran [1-9]\d* tests?", result.stderr), "No tests for " + group)

    seen = json.loads(run(HOME, "run.py", "demo").stdout)["runs"]
    check([z["cut"] for z in seen] == list("ABCDE"), "Placements incomplete")
    check([z["exchanges"] for z in seen] == [4, 4, 6, 4, 0], "Unexpected lifecycle")
    check(all(z["answers"] == seen[0]["answers"] for z in seen), "Decisions diverged")
    check(not seen[-1]["request_bytes"] and not seen[-1]["reply_bytes"], "E sent data")
    print("All placements take the same actions. E runs without an edge worker.")
    for name in ("compact", "edge", "offline"):
        res = json.loads(run(HOME, "run.py", "demo", "--profile", "profiles/" + name + ".json").stdout)
        check(res["selected"] == {"compact": "D", "edge": "C", "offline": "E"}[name], name)
    stop = run(HOME, "run.py", "demo", "--profile", "profiles/infeasible.json", expected=2)
    decision = json.loads(stop.stdout)
    check(decision["selected"] is None and "runs" not in decision, "Infeasible plan executed")
    print("The planner declines a session when every placement violates a constraint.")
    task = ["run.py", "replay", "--adapter", "examples/custom.py",
            "--trace", "examples/workorder.json"]
    play = json.loads(run(HOME, *task).stdout)
    methods = list("ABCDE") + ["cached-rpc"]
    check([x["method"] for x in play["runs"]] == methods, "Incomplete comparison")
    check(play["expected_supplied"] and play["turns"] == 5, "Wrong work order")
    check([x["exchanges"] for x in play["runs"]] == [5, 5, 7, 5, 0, 7], "Wrong call count")
    print("The trace yields the expected actions with each split and with cached RPC.")
    run(HOME, "examples/matched_rpc.py")
    print("A compound RPC and a delegated graph each resolve the inventory task in one call.")
    short, _, _, long = json.loads(run(HOME, "examples/history_sweep.py").stdout)
    for case, cheaper in [(short, "D"), (long, "C")]:
        tx = {k: v[1] for k, v in case["traffic"].items()}
        other = "C" if cheaper == "D" else "D"
        check(tx["cached_rpc"] < tx[cheaper] < tx[other], "Unexpected trace ordering")
    run(HOME, "examples/custom.py")
    run(HOME, "examples/batch.py")
    print("Retaining a long prefix reduces upload bytes relative to full replay.")
    print("A short prefix favors replay over C. Cached RPC sends fewer bytes in both cases.")


if __name__ == "__main__":
    main()
