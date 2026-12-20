"""Reconstruct the two-UE comparison from recorded blocks in the accompanying archive."""
from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path
from statistics import median
import zipfile

KIT = Path(__file__).resolve().parent / "evidence" / "AFS-Research-0.5.0.zip"
MODES = ("pf", "queue", "protect")
RUNS = (("main", 3, "initial"), ("stress", 7, "initial"), ("warm", 7, "warmed"))


def compare(load):
    """Use per-block comparators before aggregating delivery, RTT or answers."""
    compact, detailed = [], []
    for run, burst, start in RUNS:
        records = load(f"{run}-blocks.csv")
        by_key = {(int(row["block"]), row["mode"]): row for row in records}
        if len(records) != 9 or set(by_key) != {(i, m) for i in range(3) for m in MODES}:
            raise ValueError(f"Missing or duplicated block for {run}")
        summary = {"requests_per_burst": burst, "start": start, "offered_per_policy": 9 * burst}
        for mode in MODES:
            group = [by_key[i, mode] for i in range(3)]
            met, gain = 0, 0
            for i, row in enumerate(group):
                pf = by_key[i, "pf"]
                if int(row["offered"]) != 3 * burst or int(row["sent"]) != 3360:
                    raise ValueError("Offered load differs from the trial design")
                # Compare each policy only with PF from the same block.
                allowed = (int(row["recv"]) >= .95 * int(row["sent"]) and
                           float(row["goodput"]) >= .95 * float(pf["goodput"]) and
                           float(row["p95"]) <= 1.10 * float(pf["p95"]))
                extra = int(row["timely"]) > int(pf["timely"])
                if mode != "pf":
                    if str(allowed) != row["passes"] or str(allowed and extra) != row["strict_joint_win"]:
                        raise ValueError(f"Background outcome mismatch in {run}, {mode}, block {i}")
                    met += allowed
                    gain += allowed and extra
            sent = sum(int(a["sent"]) for a in group)
            received = sum(int(a["recv"]) for a in group)
            value = sum(int(a["timely"]) for a in group)
            delay = median(float(a["p95"]) for a in group)
            summary["timely_correct_" + mode] = value
            summary["bg_p95_ms_" + mode] = f"{delay:.1f}"
            detailed.append({
                "run": run, "requests_per_burst": burst, "start": start, "policy": mode,
                "offered": summary["offered_per_policy"],
                "by_two_seconds": sum(int(a["timely_finished"]) for a in group),
                "correct_without_deadline": sum(int(a["correct"]) for a in group),
                "timely_correct": value, "bg_sent": sent, "bg_received": received,
                "bg_delivery_pct": f"{100 * received / sent:.2f}",
                "bg_goodput_mbps": f"{sum(float(a['goodput']) for a in group)/3:.3f}",
                "bg_median_window_p95_ms": f"{delay:.1f}",
                "paired_blocks": len(group), "bg_limits_met": met if mode != "pf" else "",
                "joint_gain_blocks": gain if mode != "pf" else "",
            })
        compact.append(summary)
    return compact, detailed


def from_directory(path):
    def load(name):
        with (path / name).open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))
    return compare(load)


def write_csv(path, records, columns):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def export(archive, folder):
    with zipfile.ZipFile(archive) as z:
        def load(name):
            content = z.read("AFS-Research-0.5.0/expected/multiuser/" + name)
            return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
        compact, detailed = compare(load)
    folder.mkdir(parents=True, exist_ok=False)
    fields = ["requests_per_burst", "start", "offered_per_policy"]
    fields += ["timely_correct_" + m for m in MODES] + ["bg_p95_ms_" + m for m in MODES]
    write_csv(folder / "table-VIII.csv", compact, fields)
    write_csv(folder / "table-VIII-detail.csv", detailed, list(detailed[0]))
    return compact, detailed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=KIT)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a new output directory")
    compact, details = export(args.archive, args.out)
    warm = [r for r in details if r["start"] == "warmed"]
    print("After warm-up, compare the timely correct answers and background p95 RTT.")
    for row in warm:
        print(f"{row['policy']}  {row['timely_correct']} timely correct answers, "
              f"{row['bg_median_window_p95_ms']} ms background p95 RTT")
