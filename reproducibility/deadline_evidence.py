"""Explain changes in timely correct answers using recorded tasks only.

Run python deadline_evidence.py. Add --out FOLDER to inspect per-task transitions.
Requires Python 3.10 or later and the unmodified research archive in evidence/.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import itertools
import json
import math
from pathlib import Path
import zipfile

KIT = Path(__file__).resolve().parent / "evidence" / "AFS-Research-0.5.0.zip"
BASE = "AFS-Research-0.5.0/"
LABELS = {"17b": "Qwen3-1.7B", "4b": "Qwen3-4B"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def cuda_records(archive, model, seed, arm):
    """The trace lists admitted tasks. The other offered IDs are rejections."""
    name = f"data/cuda/{model}_{seed}_{arm}.json"
    trial = json.loads(archive.read(BASE + name))
    require((trial["model"], trial["seed"], trial["label"], trial["radio"]) ==
            (model, seed, arm, "fixed"), f"Wrong experimental condition in {name}")
    rows = {row["task_id"]: row for row in trial["task_records"]}
    require(len(rows) == len(trial["task_records"]) == trial["admitted"],
            f"Duplicate or missing task in {name}")
    require(trial["offered"] == 18 == trial["admitted"] + trial["blocked"]
            and rows.keys() <= set(range(18)), f"Offer mismatch in {name}")
    for row in rows.values():
        # Preserve the original clock decision if a rounded time lands on the boundary.
        gap = row["e2e_ms"] - row["deadline_offset_ms"]
        if abs(gap) > 0.0051:
            require(row["on_time"] == (gap < 0), f"Timing mismatch in {name}")
    return trial["cohort_sha"], rows


def status(row):
    if row is None:
        return "rejected"
    if not row["passed"]:
        return "incorrect"
    return "timely correct" if row["on_time"] else "late correct"


def upload_pairs(archive):
    """Join by model, cohort hash, seed and task ID, never by row position."""
    details, totals = [], []
    for model, title in LABELS.items():
        transitions = Counter()
        for seed in range(3):
            h1, replay = cuda_records(archive, model, seed, "fixed_replay")
            h2, delta = cuda_records(archive, model, seed, "fixed_delta")
            require(h1 and h1 == h2, f"Different inputs at {title}, seed {seed}")
            for tid in range(18):
                left, right = replay.get(tid), delta.get(tid)
                if left is not None and right is not None:
                    for key in ("family", "deadline_offset_ms", "final_text", "passed"):
                        require(left[key] == right[key],
                                f"{key} changed for {title}, seed {seed}, task {tid}")
                before, after = status(left), status(right)
                transitions[before, after] += 1
                details.append(dict(model=title, seed=seed, task_id=tid, cohort_sha=h1,
                                    replay=before, updates=after,
                                    replay_ms=left["e2e_ms"] if left else "",
                                    updates_ms=right["e2e_ms"] if right else "",
                                    deadline_ms=(left or right or {}).get("deadline_offset_ms", "")))
        old = sum(n for (a, b), n in transitions.items() if a == "timely correct")
        new = sum(n for (a, b), n in transitions.items() if b == "timely correct")
        shared = sum(n for (a, b), n in transitions.items() if "rejected" not in (a, b))
        earlier = transitions["late correct", "timely correct"]
        extra = transitions["rejected", "timely correct"]
        lost = old - transitions["timely correct", "timely correct"]
        require(new - old == earlier + extra - lost, "Unexplained change in timely answers")
        totals.append(dict(model=title, offered=transitions.total(), admitted_by_both=shared,
                           replay_timely=old, updates_timely=new, net_gain=new - old,
                           previously_late=earlier, newly_admitted_timely=extra, lost=lost))
    return totals, details


def workflow_times(archive):
    """Fig. 7(c) uses the ratio of the mean server time to the mean workflow time."""
    groups = json.loads(archive.read(BASE + "data/reference/openlab.json"))["c2"]["arms"]
    result = []
    for key, policy in (("pf", "PF with replay"), ("afsc", "Combined configuration")):
        tasks = groups[key]["agent"]["tasks"]
        require(len(tasks) == 9, "Unexpected sequential cohort")
        total = math.fsum(t["e2e_ms"] for t in tasks)
        inference = math.fsum(t["gpu_inf_ms"] for t in tasks)
        result.append(dict(policy=policy, mean_ms=round(total / len(tasks), 2),
                           inference_including_reload_ms=round(inference / len(tasks), 2),
                           inference_share_pct=round(100 * inference / total, 2),
                           max_ms=max(t["e2e_ms"] for t in tasks)))
    return result


def extraction_errors(archive, folder, blocks, policies, stride, block_size):
    """Use the workload generator's expected value, then replay the subtraction.

    The stored first field is the model's extraction. The second step is deterministic.
    Exclude warm-ups and compare the same (block, job) pairs across serving policies.
    """
    seen = set()
    errors = {name: set() for name in policies}
    counts = {name: Counter() for name in policies}
    with archive.open(BASE + "data/" + folder + "/broker.jsonl") as events:
        for line in events:
            event = json.loads(line)[2]
            if not isinstance(event, dict) or event.get("t") != "agent" or "rows" not in event:
                continue
            b, key = event["tag"].split("-")
            block = int(b)
            if block not in blocks or key not in policies:
                continue
            require((block, key) not in seen, "Duplicate measured window")
            seen.add((block, key))
            rows = event["rows"]
            require(len(rows) == block_size and {r["idx"] for r in rows} == set(range(block_size)),
                    f"Job IDs do not match the offered batch in {folder}")
            for row in rows:
                idx = row["idx"]
                k = block * stride + idx
                target, offset = 100 + (k * 7) % 74, 2 + (k * 5) % 7
                first = int(row["first"])
                require(row["expected"] == target - offset and
                        row["answer"] == str(first - offset), "Subtraction mismatch")
                correct = first == target
                in_time = row["latency"] <= 2
                require(row["correct"] == correct and row["timely"] == (correct and in_time),
                        "Score does not match the recorded result")
                if not correct:
                    errors[key].add((block, idx))
                counts[key].update(dict(offered=1, on_time=int(in_time),
                                        timely_correct=int(correct and in_time),
                                        late_correct=int(correct and not in_time)))
    require(seen == set(itertools.product(blocks, policies)), "Missing measured window")
    require(len({frozenset(group) for group in errors.values()}) == 1,
            f"Different failed extractions across policies in {folder}")
    return [dict(study=folder, policy=policies[k], **counts[k], extraction_errors=len(errors[k]))
            for k in policies]


def reconstruct(kit=KIT):
    with zipfile.ZipFile(kit) as archive:
        totals, tasks = upload_pairs(archive)
        times = workflow_times(archive)
        warmed = extraction_errors(archive, "multiuser/warm", range(3),
                                   {"pf": "PF", "queue": "Queue", "protect": "Guard"}, 9, 21)
        plans = {"c": "Packed", "l": "Delegated", "d": "Compact",
                 "f": "Timer-batched", "a": "Adaptive-batched"}
        bursts = extraction_errors(archive, "flight/plan", range(50, 56), plans, 43, 36)
        bursts += extraction_errors(archive, "flight/planhot", range(56, 62), plans, 43, 36)
    return {"table-IV-gains.csv": totals, "table-IV-pairs.csv": tasks,
            "fig7-time.csv": times, "table-VIII-X-errors.csv": warmed + bursts}


def export(tables, dest):
    dest.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        with (dest / name).open("x", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def explain(tables):
    for x in tables["table-IV-gains.csv"]:
        print(f"{x['model']} at fixed share: {x['replay_timely']} to {x['updates_timely']} "
              f"timely correct answers. Previously late: {x['previously_late']}. "
              f"Newly admitted and timely: {x['newly_admitted_timely']}. Lost: {x['lost']}.")
    for row in tables["fig7-time.csv"]:
        print(f"{row['policy']}: inference including reload occupied "
              f"{row['inference_share_pct']:.1f}% of mean workflow time.")
    for row in tables["table-VIII-X-errors.csv"]:
        print(f"{row['study']} / {row['policy']}: {row['late_correct']} late correct answers, "
              f"{row['extraction_errors']} extraction errors.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="a new directory for the paired CSV files")
    args = cli.parse_args()
    result = reconstruct()
    if args.out:
        if args.out.exists():
            cli.error("--out must be a new directory")
        export(result, args.out)
    explain(result)
