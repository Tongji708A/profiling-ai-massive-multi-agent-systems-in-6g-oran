"""Paper-facing checks. Run only after the underlying evidence audit."""
import csv
import json
import statistics as stats


def rows(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def one(data, **match):
    found = [r for r in data if all(r[k] == v for k, v in match.items())]
    if len(found) != 1:
        raise ValueError(f"Expected one row: {match}")
    return found[0]


def extract(root, home):
    def get(path):
        return rows(root / "expected" / path)

    results = {}
    def record(label, value, expected):
        if value != expected:
            raise RuntimeError(f"{label}: got {value} instead of {expected}")
        results[label] = value

    pub = rows(home / "evidence" / "depth_contrasts.csv")
    configs = ["qwen3_4b/auto_main", "qwen3_8b/auto_main", "qwen3_14b_awq/auto_main",
               "qwen3_32b_awq/auto_main", "qwen25_72b_awq/auto_tp4"]
    record("III.wall_savings_pct_1_and_4_streams",
           [[round(100 * float(one(pub, cfg=m, tau0="900", conc=c, depth="8",
                                    treatment="pinned", metric="wall")["saving_mean"]), 2)
             for c in ("1", "4")] for m in configs],
           [[5.21, 16.76], [6.29, 19.67], [16.55, 41.0], [20.02, 46.42], [20.78, 49.01]])
    iv = get("table-IV.csv")
    for model, expected in [("17b", [7, 33, 34]), ("4b", [5, 34, 36])]:
        group = [one(iv, model=model, arm=x) for x in ("fixed_replay", "fixed_delta", "adaptive_delta")]
        record("IV." + model + "_timely_out_of_54",
               [int(x["timely_correct"]) for x in group], expected)
        if any(int(x["offered"]) != 54 for x in group):
            raise ValueError("Bad Table IV denominator")
    # The common subset and the complete set have different denominators.
    for model in ("17", "4"):
        capture = root / "data" / "reference" / ("cuda" + model + ".json")
        arms = json.loads(capture.read_text(encoding="utf-8-sig"))["arms"]
        tasks = {n: {x["task_id"]: x for x in row["task_records"]} for n, row in arms.items()}
        common = set.intersection(*(set(group) for group in tasks.values()))
        if any(len({group[i]["final_text"] for group in tasks.values()}) != 1 for i in common):
            raise ValueError("Answers differ on a common task")
        for name in ("afsc_coord", "decoupled_strong"):
            a = tasks[name]
            record("IV." + model + "." + name + ".paired_n_bytes_all_n_bytes",
                   [len(common), sum(a[i]["ul_bytes"] for i in common),
                    len(a), sum(z["ul_bytes"] for z in a.values())],
                   [17, 81413, 18, 85852])
    gate = get("paired-gate.csv")
    record("VI.uplink_and_downlink_change_pp",
           [round(float(one(gate, regime=x)["delta_pp"]), 2)
            for x in ("ul_limited", "dl_heavy_guard")], [3.07, -0.43])
    transfer = one(get("table-VII.csv"), regime="joint_squeeze", setting="fullcost")
    record("VII.full_copy_old_gap_and_fresh_cost_check_pp",
           [round(float(transfer[k]), 2) for k in ("original_gap_pp", "change_pp")], [-9.56, 12.15])
    warm = get("multiuser/warm-blocks.csv")
    for mode, tail in (("pf", 46.1), ("queue", 372.1), ("protect", 138.1)):
        group = [row for row in warm if row["mode"] == mode]
        record("VIII." + mode + "_timely_offered_p95ms",
               [sum(int(row["timely"]) for row in group), sum(int(row["offered"]) for row in group),
                round(stats.median(float(row["p95"]) for row in group), 1)], [59, 63, tail])
    # Retain delivery percentages in the supplementary detail export.
    for label, offers, pf_pct in (("main", 27, 90.23), ("stress", 63, 88.34), ("warm", 63, 100.0)):
        trial = get("multiuser/" + label + "-blocks.csv")
        for mode in ("pf", "queue", "protect"):
            entries = [row for row in trial if row["mode"] == mode]
            sent = sum(int(row["sent"]) for row in entries)
            received = sum(int(row["recv"]) for row in entries)
            record(f"VIII.{label}.{mode}.offers_delivery_pct",
                   [sum(int(row["offered"]) for row in entries), round(100 * received / sent, 2)],
                   [offers, pf_pct if mode == "pf" else 100.0])
    ix = get("pfguard/summary.csv")
    for arm, result in [("p", 76), ("c", 470), ("g", 458)]:
        group = [row for row in ix if row["arm"] == arm]
        record("IX." + arm + "_offers_and_timely",
               [sum(int(x[k]) for x in group) for k in ("offered", "timely")], [516, result])
    flight = get("flight/summary.csv")
    for arm, expected in (("c", [96, 216, 2029]), ("l", [196, 216, 1011])):
        row = one(flight, load="planhot", arm=arm)
        record("X." + arm + "_timely_offered_ms",
               [int(row["timely"]), int(row["offered"]), round(float(row["median_ms"]))], expected)
    scored = get("flight/blocks.csv")
    windows = scored + get("guard/blocks.csv")
    if not all(float(w["goodput"]) == 3.84 for w in windows):
        raise ValueError("Background goodput differs in a scored window")
    warm = get("flight/warmup.csv") + get("guard/warmup.csv")
    initial = [float(w["goodput"]) for w in warm if w["arm"] == "p"]
    record("X.serial_warmup_goodput_Mbps", [round(min(initial), 2), round(max(initial), 2)], [2.16, 2.32])
    block = one([w for w in scored if w["arm"] == "a" and w["passes"] == "False"], run="plan")
    if sum(w["arm"] == "a" and w["passes"] == "False" for w in scored) != 1:
        raise ValueError("Check all adaptive blocks")
    serial = one(scored, run=block["run"], block=block["block"], arm="p")
    t0, t1 = float(serial["p95"]), float(block["p95"])
    if t1 <= 1.10 * t0:
        raise ValueError("Missing paired delay excursion")
    record("X.serial_adaptive_p95_ms_increase_pct",
           [round(t0, 2), round(t1, 2), round((t1 / t0 - 1) * 100, 2)], [53.05, 59.52, 12.20])
    for arm, hits in (("c", 281), ("l", 396), ("a", 396), ("d", 396), ("f", 396)):
        b = [w for w in scored if w["arm"] == arm]
        record("X." + arm + ".offered_correct_timely",
               [sum(int(w[col]) for w in b) for col in ("offered", "correct", "timely")], [432, 396, hits])
    record("X.adaptive_minus_timer_ms",
           round(float(one(get("flight/paired.csv"), load="all", test="a", reference="f")["median_paired_ms"]), 2), 1.15)
    xi = rows(root / "dynamic/pooled/summary.csv")
    record("XI.scored_episodes", sum(int(z["n"]) for z in xi), 576)
    for arm, expected in [("K", [387, 29, 48]), ("V", [387, 28, 48]),
                          ("A", [144, 47, 48]), ("M", [144, 47, 48])]:
        row = one(xi, task="relay", arm=arm)
        record("XI." + arm + "_calls_hits_scenes",
               [int(row[k]) for k in ("rpc", "t1000", "n")], expected)
    pair = one(rows(root / "dynamic/pooled/paired.csv"), task="relay", arm="A", ref="M")
    record("XI.matched_median_low_high_ms", [round(float(pair[k]), 1) for k in ("delta", "low", "high")],
           [-6.6, -17.7, 5.1])
    moving = one(rows(root / "dynamic/pooled/paired.csv"), task="moving", arm="A", ref="M")
    record("XI.moving_median_low_high_ms", [round(float(moving[k]), 1) for k in ("delta", "low", "high")],
           [3.5, 1.6, 5.3])
    return results


def interpret(values):
    """Explain the paired comparisons that determine attribution."""
    c = values["X.c.offered_correct_timely"]
    d = values["X.l.offered_correct_timely"]
    base, adaptive, difference = values["X.serial_adaptive_p95_ms_increase_pct"]
    initial, final = values["XI.V_calls_hits_scenes"], values["XI.A_calls_hits_scenes"]
    med, lo, hi = values["XI.matched_median_low_high_ms"]
    return [
        f"Packed and delegated serving each gave {d[1]} correct answers. "
        f"Delegation brought {d[2] - c[2]} more within the two-second deadline.",
        f"In the exceptional block, background p95 RTT rose from {base:.2f} ms "
        f"with Serial to {adaptive:.2f} ms with adaptive batching. "
        f"The increase of {difference:.1f}% exceeded the 10% allowance.",
        f"Local repair reduced warehouse calls from {initial[0]} to {final[0]}. "
        f"With repair held fixed, the paired AFS-C minus cached RPC median "
        f"was {med:.1f} ms. The 95% interval [{lo:.1f}, {hi:.1f}] ms spans zero.",
    ]

