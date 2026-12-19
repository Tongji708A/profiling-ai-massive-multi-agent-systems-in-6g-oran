"""Rebuild and compare five published summaries without modifying raw records."""
import argparse
import csv
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "vllm_4gpu_20261001" / "exp" / "r260401"
COUNTS = {"stage_records.csv": 63520, "depth_pairs.csv": 5800,
          "depth_contrasts.csv": 1240, "exponents.csv": 58}


def tidy(x):
    if isinstance(x, dict):
        return {k.replace("\\", "/"): tidy(v) for k, v in x.items()}
    if isinstance(x, list):
        return [tidy(v) for v in x]
    if isinstance(x, str):
        return x.replace("\\", "/")
    return x


def compare(a, b, where):
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            raise ValueError(f"Fields differ at {where}")
        for k in a:
            compare(a[k], b[k], f"{where}.{k}")
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            raise ValueError(f"Length differs at {where}")
        for i, (x, y) in enumerate(zip(a, b)):
            compare(x, y, f"{where}[{i}]")
    elif a != b:
        try:
            x, y = float(a), float(b)
        except (TypeError, ValueError):
            raise ValueError(f"Text mismatch at {where}") from None
        if not (math.isclose(x, y, rel_tol=1e-8, abs_tol=1e-8)
                or (math.isnan(x) and math.isnan(y))):
            raise ValueError(f"Number mismatch at {where}")


def check(src, dst):
    for name, count in COUNTS.items():
        with (src / name).open(newline="", encoding="utf-8-sig") as a, \
                (dst / name).open(newline="", encoding="utf-8-sig") as b:
            reader1, reader2 = csv.DictReader(a), csv.DictReader(b)
            if reader1.fieldnames != reader2.fieldnames:
                raise ValueError(f"Headers differ for {name}")
            for i in range(count):
                x, y = next(reader1, None), next(reader2, None)
                if x is None or y is None:
                    raise ValueError(f"Truncated table: {name}")
                compare(tidy(x), tidy(y), f"{name} line {i+2}")
            if next(reader1, None) is not None or next(reader2, None) is not None:
                raise ValueError(f"Extra rows in {name}")
    a, b = [tidy(json.loads((d / "kv_bytes.json").read_text(encoding="utf8"))) for d in (src, dst)]
    for obj in (a, b):
        obj["session_state"].sort(key=lambda row: json.dumps(row, sort_keys=True))
        if len(obj["kv_per_config"]) != 14:
            raise ValueError("Incorrect configuration count")
    compare(a, b, "kv_bytes.json")


def explain(folder):
    """Trace one aggregate back to its two matched rows."""
    with (folder / "depth_contrasts.csv").open(newline="", encoding="utf-8-sig") as stream:
        rows = [row for row in csv.DictReader(stream)
                if tidy(row["cfg"]) == "qwen25_72b_awq/auto_tp4" and row["depth"] == "8"
                and row["tau0"] == "900" and row["metric"] == "wall"
                and row["treatment"] == "pinned" and row["conc"] in ("1", "4")]
    if len(rows) != 2 or {row["conc"] for row in rows} != {"1", "4"}:
        raise ValueError("Missing or ambiguous Qwen2.5-72B comparison")
    saving = {row["conc"]: float(row["saving_mean"]) * 100 for row in rows}
    print("Qwen2.5-72B-AWQ with an eight-stage workflow and a 900-token prefix")
    print(f"Mean wall time saved by prefix reuse versus replay: "
          f"{saving['1']:.2f}% with one stream and {saving['4']:.2f}% with four streams.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "generated" / "vllm")
    dest = parser.parse_args().out.resolve()
    if dest.exists():
        parser.error("Specify a new output directory")
    data = EXPERIMENT / "results"
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp) / "results"
        for path in list(data.glob("*/*/server_info.json")) + list(data.glob("*/*/cells/*.json")):
            target = work / path.relative_to(data)
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, target)
        subprocess.run([sys.executable, "-B", "-X", "utf8", str(EXPERIMENT / "summarize.py"),
                        str(work)], check=True, stdout=subprocess.PIPE)
        check(data / "summary", work / "summary")
        explain(work / "summary")
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copytree(work / "summary", dest)
    print(f"Reconstructed tables and cache measurements are in {dest}")


if __name__ == "__main__":
    main()
