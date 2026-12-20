"""Rebuild Fig. 9 from the recorded two-UE windows (manuscript v2.5.10).

The source archive remains unchanged. The background UE, policy and radio
records have different time bases. Only time differences within a clock and
phase-relative schedules are used. No cross-host timing is inferred.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from math import ceil
from pathlib import Path
from statistics import median
import zipfile

MODES = ("pf", "queue", "protect")
BLOCKS = range(3)
PROBES_PER_SECOND = 480
BIN = 48
PER_TRIAL = 3360
THRESHOLD = 100.0


def require(condition, message):
    if not condition:
        raise ValueError(message)


def p95(values):
    # Same nearest-rank definition as the two-UE client.
    return sorted(values)[ceil(.95 * len(values))-1]


def read_data(path):
    top = "AFS-Research-0.5.0/data/multiuser/warm/"
    with zipfile.ZipFile(path) as outer:
        if top + "broker.jsonl" in outer.namelist():
            records = {k: outer.read(top + k) for k in
                       ("broker.jsonl", "policy.jsonl", "radio.jsonl.gz")}
        else:
            archived = outer.read("afs-review/evidence/AFS-Research-0.5.0.zip")
            with zipfile.ZipFile(io.BytesIO(archived)) as inner:
                records = {k: inner.read(top + k) for k in
                           ("broker.jsonl", "policy.jsonl", "radio.jsonl.gz")}
    events = [json.loads(v)[2] for v in records["broker.jsonl"].splitlines()]
    policy = [json.loads(v) for v in records["policy.jsonl"].splitlines()]
    radio = [json.loads(v) for v in gzip.decompress(records["radio.jsonl.gz"]).splitlines()]
    return events, policy, radio


def first_guard(events, policy, radio, block):
    """Match the first requested override with its first issued decision."""
    tag = f"{block}-protect"
    ticks = [r for r in policy if r["tag"] == tag]
    feedback = {r["idx"]: r for r in events if r["t"] == "bg" and r["tag"] == tag}
    first = next(i for i, v in enumerate(ticks) if v["reason"] == "protect_background")
    active = next(i for i, v in enumerate(ticks) if v["ul"] == v["dl"] == .35)
    require(first < active, "Expected a deferred first override")
    require(all(v["reason"] == "protect_background" for v in ticks[first:active+1]),
            "The first override was not continuously requested")
    start, end = ticks[first], ticks[active]
    prior = next(i for i in range(first, 0, -1) if ticks[i]["ul"] != ticks[i-1]["ul"])
    require(start["at"] - ticks[prior]["at"] < .5 <= end["at"] - ticks[prior]["at"],
            "First override inconsistent with minimum dwell")
    for point in (start, end):
        bg = point["bg"]
        require(feedback[bg["idx"]] == bg and bg["p95"] > THRESHOLD,
                "Missing contemporaneous background feedback")
    # E2 sequence matching confirms the setting. Timing below uses policy ticks only.
    index, update = next((i, r[1]) for i, r in enumerate(radio)
                         if r[0] == "update" and r[1]["seq"] == end["seq"])
    require(update["ok"] and abs(update["ul"] - .35) < .001, "Missing acknowledgment")
    readback = next(r[1] for r in radio[index+1:]
                    if r[0] == "s" and r[1] >= update["t_ms"] and abs(r[2] - .35) < .001)
    next_command = next((r[1]["t_ms"] for r in radio[index+1:] if r[0] == "update"), float("inf"))
    require(readback < next_command, "Missing matching weight readback")
    return dict(block=block+1, flag_seq=start["seq"], decision_seq=end["seq"],
                flag_p95_ms=start["bg"]["p95"], decision_p95_ms=end["bg"]["p95"],
                flag_delivery=start["bg"]["delivery"], decision_delivery=end["bg"]["delivery"],
                elapsed_policy_ms=1000*(end["at"]-start["at"]),
                age_at_flag_ms=1000*start["bg_age"], age_at_decision_ms=1000*end["bg_age"])


def reconstruct(path):
    events, policy, radio = read_data(path)
    rows = {r["tag"]:r for r in events if r["t"] == "bgsum"}
    jobs = {r["tag"]:r for r in events if r["t"] == "agent"}
    guarded = [first_guard(events, policy, radio, i) for i in BLOCKS]
    traces, pooled, time_rows, summaries = {}, {}, [], []
    for mode in MODES:
        blocks = [rows[f"{i}-{mode}"] for i in BLOCKS]
        vectors = [x["rtt"] for x in blocks]
        for r, v in zip(blocks, vectors):
            require(r["sent"] == r["recv"] == len(v) == PER_TRIAL and None not in v,
                    "Pooling requires full delivery in each warmed block")
            require(abs(p95(v)-r["p95"]) < .001, "Window percentile mismatch")
        scored = [j for b in BLOCKS for j in jobs[f"{b}-{mode}"]["rows"]]
        require(len(scored) == 63 and all(i["latency"] <= 2 for i in scored),
                "Unexpected deadline outcome")
        require(sum(i["correct"] for i in scored) == sum(i["timely"] for i in scored) == 59,
                "Unexpected task outcome")
        bins = []
        for start in range(0, PER_TRIAL, BIN):
            block_p95 = [p95(v[start:start+BIN]) for v in vectors]
            row = {"policy":mode, "send_start_s": start/PROBES_PER_SECOND,
                   "send_end_s": (start+BIN)/PROBES_PER_SECOND,
                   "median_p95_ms": median(block_p95)}
            row.update({f"block_{i+1}_p95_ms": x for i,x in enumerate(block_p95)})
            time_rows.append(row)
            bins.append(row["median_p95_ms"])
        traces[mode] = bins
        values = sorted(v for trial in vectors for v in trial)
        pooled[mode] = values
        summaries.append({"policy": mode, "probes": len(values),
                          "over_100_ms": sum(v > THRESHOLD for v in values),
                          "whole_window_median_p95_ms": median(r["p95"] for r in blocks)})
    return traces, pooled, time_rows, guarded, summaries


def write_csv(out, name, table):
    with (out / name).open("x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(table[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(table)


def draw(out, traces, pooled, time_rows, guarded, summaries):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    import numpy as np

    plt.rcParams.update({
        "font.family":"serif", "font.serif":["Times New Roman", "Liberation Serif", "DejaVu Serif"],
        "pdf.fonttype":42, "ps.fonttype":42, "font.size":8.2, "axes.labelsize":8.4,
        "xtick.labelsize":7.7, "ytick.labelsize":7.7, "axes.linewidth":.65,
        "axes.spines.top":False, "axes.spines.right":False, "xtick.major.size":2.8,
        "ytick.major.size":2.8, "xtick.major.width":.65, "ytick.major.width":.65,
        "grid.color":"#C6CED5", "grid.linewidth":.45, "axes.axisbelow":True})
    fig = plt.figure(figsize=(7.16, 2.26))
    panels = fig.add_gridspec(1, 3, left=.067, right=.986, top=.82, bottom=.255,
                               wspace=.345, width_ratios=[1.36,1.02,1.09])
    a,b,c = [fig.add_subplot(panels[i]) for i in range(3)]
    blue, green, ink, red = "#0055A2","#007352","#273746","#A53621"
    modes = (("pf","PF",ink,"--","^"),("queue","Queue",blue,"-","s"),
             ("protect","Guard",green,"-","o"))
    for ax in (a,b,c):
        ax.yaxis.grid(True, linestyle=(0,(2.6,2.4)))
    for i,stamp in enumerate((.60,2.65,4.70)):
        a.axvline(stamp, color="#84909B", lw=.7, ls=(0,(2.5,2.4)), zorder=1,
                  label="Burst" if i==0 else "_nolegend_")
    for mode,label,color,ls,mk in modes:
        x = np.array([r["send_start_s"]+.05 for r in time_rows if r["policy"] == mode])
        a.plot(x,traces[mode],color=color,lw=1.05,ls=ls,marker=mk,markevery=(2,7),
               mfc="white" if mode=="queue" else color,ms=3,mec=color,mew=.7,label=label)
    a.set_xlim(0,7);a.set_xticks(range(8))
    a.set_ylim(0,460);a.set_yticks([0,100,200,300,400])
    a.set_ylabel("Bin p95 RTT (ms)",labelpad=3)
    a.set_xlabel("Scheduled send time (s)")
    handles, labels = a.get_legend_handles_labels()
    a.legend(handles[1:]+handles[:1],labels[1:]+labels[:1],loc="lower center",bbox_to_anchor=(.5,1.025),borderaxespad=0,fontsize=7.3,ncol=4,
             frameon=False,columnspacing=.70,handlelength=1.22,handletextpad=.35)
    a.text(.5,-.355,"(a)  Background probes",ha="center",va="top",transform=a.transAxes)
    b.set_ylim(0,210);b.set_yticks([0,50,100,150,200])
    b.set_xlim(.62,3.77)
    b.set_xticks([1,2,3], ["Block 1", "Block 2", "Block 3"])
    b.axhline(100, color="#787F84",lw=.8,ls=(0,(3,2)))
    for row in guarded:
        i = row["block"]
        y0,y1 = row["flag_p95_ms"],row["decision_p95_ms"]
        b.plot([i,i],[y0,y1],color=ink,lw=1.15)
        b.scatter([i],[y0],edgecolor=ink,facecolor="white",s=18,lw=1,zorder=4)
        b.scatter([i],[y1],marker="D",edgecolor=green,facecolor=green,s=15,lw=.55,zorder=4)
        b.text(i,y1+9,f"{y1:.0f}",ha="center",va="bottom",fontsize=7.25,color=green)
        wait = row["elapsed_policy_ms"]
        b.annotate(f"Wait\n{wait:.0f} ms", (i, (y0+y1)/2), xytext=(4,0),
                   textcoords="offset points",ha="left",va="center",linespacing=1.04,
                   fontsize=7.0,color=ink, bbox=dict(facecolor="white", edgecolor="none", pad=.15))
    b.set_xlabel("From trigger to selection")
    b.set_ylabel("Feedback p95 RTT (ms)",labelpad=2.3)
    h=[Line2D([0],[0],ls="",marker="o",mfc="white",mec=ink,ms=4,label="Trigger"),
       Line2D([0],[0],ls="",marker="D",color=green,ms=3.6,label="Weights selected")]
    b.legend(handles=h,loc="lower center",bbox_to_anchor=(.50,1.025),borderaxespad=0,
             handlelength=.7,columnspacing=.75,handletextpad=.35,fontsize=7.35,ncol=2,frameon=False)
    b.text(.5,-.355,"(b)  First guard action",ha="center",va="top",transform=b.transAxes)
    b.text(2.2,70,"100 ms threshold",fontsize=7.1,color="#4B545A",ha="center")
    c.set_xlim(0,535);c.set_ylim(0,103);c.set_yticks([0,25,50,75,100]);c.set_xticks([0,100,200,300,400,500])
    c.axvline(100,color="#858E95",ls=(0,(3,2)),lw=.75)
    legend=[]
    for mode,label,color,ls,marker in modes:
        values=np.asarray(pooled[mode])
        xs=np.unique(np.r_[0,values,100.,535])
        pct=100*(len(values)-np.searchsorted(values,xs,side="right"))/len(values)
        c.step(xs,pct,where="post",ls=ls,color=color,lw=1.15)
        above=100*np.mean(values>100)
        c.plot(100,above,mfc="white" if mode=="queue" else color,mec=color,
               marker=marker,ms=3.45,clip_on=False,mew=.85)
        percentage = "0%" if above==0 else f"{above:.1f}%"
        legend.append(Line2D([], [], color=color, ls=ls, lw=1.0, marker=marker, ms=3.3,
                             mec=color, mfc="white" if mode=="queue" else color, mew=.75,
                             label=f"{label} ({percentage})"))
    c.set_ylabel("Replies above threshold (%)",labelpad=2)
    c.set_xlabel("RTT threshold (ms)")
    c.legend(handles=legend, title="RTT above 100 ms", title_fontsize=7.5, fontsize=7.25,
             frameon=False, loc="upper right", handlelength=1.46, handletextpad=.44,
             labelspacing=.49, borderaxespad=.10, alignment="left")
    c.text(.50,-.355,"(c)  Delay distribution",ha="center",va="top",transform=c.transAxes)
    fig.savefig(out/"fig9_dual.pdf",bbox_inches="tight",pad_inches=.035,metadata={"CreationDate":None})
    fig.savefig(out/"fig9_dual.png",dpi=350,bbox_inches="tight",pad_inches=.035)
    plt.close(fig)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path,help="AFS-Research or AFS-Reviewer zip file")
    parser.add_argument("out",type=Path,help="New output directory")
    parser.add_argument("--csv-only",action="store_true",help="Read data without plotting libraries")
    args=parser.parse_args()
    if args.out.exists():
        parser.error("Use a new output directory")
    traces,pooled,rows,guarded,summary=reconstruct(args.archive)
    args.out.mkdir(parents=True)
    write_csv(args.out,"fig9-time.csv",rows)
    write_csv(args.out,"fig9-guard.csv",guarded)
    write_csv(args.out,"fig9-background.csv",summary)
    if not args.csv_only:
        draw(args.out,traces,pooled,rows,guarded,summary)


if __name__=="__main__":
    main()
