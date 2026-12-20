"""Offline author/reviewer entry point. Run from anywhere, without -O."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import zipfile

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME))
KIT = HOME / "evidence" / "AFS-Research-0.5.0.zip"
ENV = {**os.environ, "PYTHONPATH": str(HOME / "src"), "PYTHONDONTWRITEBYTECODE": "1",
       "PYTHONUTF8": "1", "PYTHONNOUSERSITE": "1", "PIP_NO_INDEX": "1",
       "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_USER": "0", "PIP_CONFIG_FILE": os.devnull,
       "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
ENV.pop("PYTHONOPTIMIZE", None)


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root):
    lines = (root / "SHA256SUMS.txt").read_text(encoding="utf-8-sig").splitlines()
    for line in lines:
        h, path = line.split("  ", 1)
        target = root / path
        check(target.resolve().is_relative_to(root.resolve()), "Unexpected file path")
        check(target.is_file(), "Missing file: " + path)
        check(digest(target) == h, "Checksum mismatch: " + path)
    return len(lines)


def run(folder, *args, timeout=180, full=False):
    env = ENV.copy()
    # Use only the standard library and explicitly supplied source in portable mode.
    flags = ["-B", "-X", "utf8"]
    if not full:
        flags.append("-S")
    else:
        env.pop("PYTHONNOUSERSITE", None)
    proc = subprocess.run([sys.executable, *flags, *map(str, args)], cwd=folder,
                          env=env, capture_output=True, text=True,
                          encoding="utf8", errors="replace", timeout=timeout)
    if proc.returncode:
        print(proc.stdout[-1800:], proc.stderr[-2200:], file=sys.stderr)
        raise RuntimeError(f"Exit {proc.returncode} from {args[0]}")
    return proc


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.reader(f))


def evidence(dest, full):
    with zipfile.ZipFile(KIT) as z:
        for n in z.namelist():
            check(n.startswith("AFS-Research-0.5.0/") and (dest / n).resolve().is_relative_to(dest.resolve()),
                  "Unexpected evidence path")
        z.extractall(dest)
    root = dest / "AFS-Research-0.5.0"
    total = verify(root)
    print("Reconstructing the comparisons from recorded runs...", flush=True)
    if full:
        result = run(root, "accept.py", full=True, timeout=600)
        counts = list(map(int, re.findall(r"Ran (\d+) tests?", result.stderr + result.stdout)))
        check(sum(counts) == 44, "Full suite test count")
        print("The archived package also runs with its optional local component checks.", flush=True)
    # Each command uses a separate output directory. Compare every row.
    evidence_tables = []
    runs = [
        ("verify.py", "expected"),
        ("multiuser/audit.py", "expected/multiuser"),
        ("pfguard/audit.py", "expected/pfguard"),
        ("guard/audit.py", "expected/guard"),
        ("flight/audit.py", "expected/flight"),
        ("static_scene/audit.py", "static_scene/expected"),
    ]
    for script, ref in runs:
        out = dest / "rebuilt" / script.split("/")[0].split(".")[0]
        out.mkdir(exist_ok=True, parents=True)
        run(root, script, "--out", out, timeout=240)
        sources = sorted((root / ref).glob("*.csv"))
        for original in sources:
            new = out / original.name
            expected = rows(original)
            check(rows(new) == expected, f"Mismatch: {ref}/{original.name}")
            evidence_tables.append({"path": f"{ref}/{original.name}", "rows": len(expected) - 1})

    run(root, "stability.py")
    run(root, "dynamic/verify.py", timeout=330)
    for ref in ("dynamic/expected", "dynamic/expected2", "dynamic/pooled"):
        for original in sorted((root / ref).glob("*.csv")):
            evidence_tables.append({"path": f"{ref}/{original.name}", "rows": len(rows(original)) - 1})

    check(len(evidence_tables) == 39, "Expected 39 CSV comparisons")
    check(verify(root) == total, "Frozen files changed")
    # The compact table and the figure reuse the same paired observations.
    from table_viii import export as table_export
    from rebuild_figure9 import reconstruct, write_csv
    expanded = dest / "two-ue"
    compact, detail = table_export(KIT, expanded)
    _, _, bins, guards, tail = reconstruct(KIT)
    for name, records in [("fig9-time.csv", bins), ("fig9-guard.csv", guards),
                          ("fig9-background.csv", tail)]:
        write_csv(expanded, name, records)
    for name in ("table-VIII.csv", "table-VIII-detail.csv", "fig9-time.csv",
                 "fig9-guard.csv", "fig9-background.csv"):
        check(rows(expanded / name) == rows(HOME / "two-ue" / name), "Mismatch: " + name)
    for row in detail:
        if row["start"] == "warmed":
            data = next(s for s in tail if s["policy"] == row["policy"])
            check(f"{data['whole_window_median_p95_ms']:.1f}" == row["bg_median_window_p95_ms"],
                  "Table VIII and the full window probes differ")
    # Keep common admissions separate from tasks admitted under only one format.
    from deadline_evidence import reconstruct as deadline_tables, export as save_tables
    tables = deadline_tables(KIT)
    save_tables(tables, dest / "deadlines")
    for name in tables:
        check(rows(dest / "deadlines" / name) == rows(HOME / "deadlines" / name),
              "Mismatch in paired evidence: " + name)
    summary = {k: v for k, v in tables.items() if k != "table-IV-pairs.csv"}
    # Most results use the replayed tables. Table III reads a separate public export.
    from claims import extract, interpret
    claims = extract(root, HOME)
    return {"deadlines": summary, "table_viii":compact, "guard_decisions":guards, "background_tail":tail,
            "kit_sha256": digest(KIT), "files": total, "tables": evidence_tables,
            "full_component_suite": full, "claims": claims, "interpretation": interpret(claims)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--quick", action="store_true", help="software tests only")
    p.add_argument("--full", action="store_true", help="also run the original pip/jsonschema suite")
    p.add_argument("--out", type=Path, help="save a new JSON receipt")
    args = p.parse_args()
    if not __debug__ or sys.version_info < (3, 10):
        p.error("Use Python 3.10 or later without -O")
    if args.quick and args.full:
        p.error("Choose --quick or --full")
    if args.out and args.out.exists():
        p.error("--out must name a new file")
    receipt = {"python": platform.python_version(), "platform": platform.system(),
               "release": "0.6.0rc4", "tests": {}}
    receipt["checked_files"] = verify(HOME)
    wheels = sorted((HOME / "dist").glob("*.whl"))
    check(len(wheels) == 3, "Expected three bundled wheels")
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as archive:
            members = [p for p in archive.namelist() if p.endswith(".py")]
            check(bool(members), "No Python files in " + wheel.name)
            for member in members:
                check(archive.read(member) == (HOME / "src" / member).read_bytes(),
                      "Source and wheel differ: " + member)
    receipt["wheel_sha256"] = {w.name: digest(w) for w in wheels}
    print("Running the device and edge examples from the bundled source...", flush=True)
    for group in ["core", "sdk", "feedback", "placement"]:
        result = run(HOME, "-m", "unittest", "discover", "-s", "tests/" + group, "-v")
        count = int(re.search(r"Ran (\d+) tests?", result.stderr).group(1))
        check(count > 0, "No tests for " + group)
        receipt["tests"][group] = count

    seen = json.loads(run(HOME, "run.py", "demo").stdout)["runs"]
    check([z["cut"] for z in seen] == list("ABCDE"), "Placements incomplete")
    check([z["exchanges"] for z in seen] == [4, 4, 6, 4, 0], "Unexpected lifecycle")
    check(all(z["answers"] == seen[0]["answers"] for z in seen), "Decisions diverged")
    receipt["five_cuts"] = seen
    for name in ("compact", "edge", "offline"):
        res = json.loads(run(HOME, "run.py", "demo", "--profile", "profiles/" + name + ".json").stdout)
        check(res["selected"] == {"compact": "D", "edge": "C", "offline": "E"}[name], name)
        receipt.setdefault("plans", {})[name] = res["selected"]
    refused = subprocess.run([sys.executable, "-B", "-S", "run.py", "demo",
                              "--profile", "profiles/infeasible.json"],
                             cwd=HOME, env=ENV, text=True, encoding="utf8",
                             capture_output=True, timeout=30)
    blocked = json.loads(refused.stdout)
    check(refused.returncode == 2 and blocked["selected"] is None and
          "runs" not in blocked and all(x["excluded"] for x in blocked["estimates"]),
          "Infeasible demo should stop before execution")
    receipt["infeasible"] = blocked
    task = ["run.py", "replay", "--adapter", "examples/custom.py",
            "--trace", "examples/workorder.json"]
    play = json.loads(run(HOME, *task).stdout)
    methods = list("ABCDE") + ["cached-rpc"]
    check([x["method"] for x in play["runs"]] == methods, "Incomplete comparison")
    check(play["expected_supplied"] and play["turns"] == 5, "Wrong work order")
    check([x["exchanges"] for x in play["runs"]] == [5, 5, 7, 5, 0, 7], "Wrong call count")
    receipt["adapter"] = play
    receipt["rpc"] = json.loads(run(HOME, "examples/matched_rpc.py").stdout)
    receipt["history"] = json.loads(run(HOME, "examples/history_sweep.py").stdout)
    short, _, _, long = receipt["history"]
    for case, cheaper in [(short, "D"), (long, "C")]:
        tx = {k: v[1] for k, v in case["traffic"].items()}
        other = "C" if cheaper == "D" else "D"
        check(tx["cached_rpc"] < tx[cheaper] < tx[other], "Unexpected trace ordering")
    run(HOME, "examples/custom.py")
    run(HOME, "examples/batch.py")
    print("The action sequence stays the same across cuts. E makes no edge calls.", flush=True)
    if not args.quick:
        with tempfile.TemporaryDirectory(prefix="afs-") as temp:
            receipt["evidence"] = evidence(Path(temp), args.full)
        for gain in receipt["evidence"]["deadlines"]["table-IV-gains.csv"]:
            print(f"{gain['model']} at fixed share gained {gain['net_gain']} timely correct answers. "
                  f"{gain['previously_late']} had arrived late. "
                  f"{gain['newly_admitted_timely']} came from newly admitted workflows.")
        print("In the warmed seven-request bursts, the same extraction errors remained under all policies.")
        print("The guard reduced the long tail but missed the delay limits relative to PF.")
        for line in receipt["evidence"]["interpretation"]:
            print(line)
        print("These results use recorded timings. No new latency was measured.")
    if args.out:
        args.out.parent.mkdir(exist_ok=True, parents=True)
        with args.out.open("x", encoding="utf8") as f:
            json.dump(receipt, f, indent=2, ensure_ascii=False)
        print(f"Task comparisons and source digests are in {args.out}")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired, zipfile.BadZipFile) as exc:
        print("FAIL  " + str(exc), file=sys.stderr)
        raise SystemExit(1) from None
