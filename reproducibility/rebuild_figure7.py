"""Rebuild Fig. 7 from the archived testbed records for the revised manuscript.

Supply the AFS-Reviewer ZIP or the original AFS-Research archive and a new directory.
Dependencies used for the manuscript: NumPy 2.2.6, Matplotlib 3.10.9, Times New Roman.
"""

from __future__ import annotations
import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec

SOURCE_SHA256 = "19c7183724b01a800c37adc2decf25cb09adab4fd5459756eb68e09394bc3212"


def load_records(package):
    dataset = "AFS-Research-0.5.0/data/reference/openlab.json"
    with zipfile.ZipFile(package) as z:
        if dataset in z.namelist():
            raw = z.read(dataset)
        else:
            with zipfile.ZipFile(io.BytesIO(z.read("afs-review/evidence/AFS-Research-0.5.0.zip"))) as sub:
                raw = sub.read(dataset)
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the original recorded testbed data")
    return json.loads(raw.decode("utf-8-sig"))


PAL = {
    "ink": "#000000",
    "line": "#262626",
    "navy": "#003366",
    "host": "#1F4E79",
    "blue": "#0055B3",
    "teal": "#006B38",
    "red": "#B82514",
    "slate": "#5A6577",
    "brown": "#9A6324",
    "guide": "#BFBFBF",
    "blue_fill": "#BFD9F2",
    "teal_fill": "#B3E2C7",
    "amber_fill": "#F8CBB8",
    "grey_fill": "#DCDCDC",
    "sat_bg": "#F3F5F8",
}


def setup_style() -> None:
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
        "mathtext.fontset": "custom",
        "mathtext.rm": "Times New Roman",
        "mathtext.it": "Times New Roman:italic",
        "mathtext.bf": "Times New Roman:bold",
        "font.size": 8.5,
        "axes.titlesize": 8.5,
        "axes.titleweight": "normal",
        "axes.labelsize": 8.5,
        "axes.labelcolor": PAL["ink"],
        "text.color": PAL["ink"],
        "xtick.labelsize": 8.0,
        "ytick.labelsize": 8.0,
        "xtick.color": PAL["ink"],
        "ytick.color": PAL["ink"],
        "legend.fontsize": 7.6,
        "legend.fancybox": False,
        "legend.framealpha": 1.0,
        "axes.edgecolor": PAL["line"],
        "axes.linewidth": 0.75,
        "grid.color": PAL["guide"],
        "grid.linestyle": "--",
        "grid.linewidth": 0.50,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "axes.spines.top": False,
        "axes.spines.right": False,
    })


def add_ieee_sublabel(ax: plt.Axes, label: str, y: float = -0.28) -> None:
    """Place IEEE Transactions lowercase subfigure label centered below the x-axis."""
    ax.text(
        0.5, y, label,
        transform=ax.transAxes,
        ha="center", va="top",
        fontsize=8.5, fontweight="normal", color=PAL["ink"],
    )


def make_figure(ol):
    c1 = ol["c1"]
    c2 = ol["c2"]
    interop = ol["remote"]

    fig = plt.figure(figsize=(7.16, 4.18))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.05, 1.00], hspace=0.56, wspace=0.45)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[1, 0])
    ax_d = fig.add_subplot(gs[1, 1])

    # Panel (a)
    pf_trials = [t for t in c1["trials"] if t["mode"] == "pf"]
    af_trials = [t for t in c1["trials"] if t["mode"] == "afsc"]
    xt = np.arange(len(pf_trials))
    w = 0.35
    rtt_pf = [t["udp_agent"]["rtt_p50"] for t in pf_trials]
    rtt_af = [t["udp_agent"]["rtt_p50"] for t in af_trials]
    bg_pf_c1 = float(np.mean([t["udp_bg"]["mbps_rx"] for t in pf_trials]))
    bg_af_c1 = float(np.mean([t["udp_bg"]["mbps_rx"] for t in af_trials]))

    ax_a.bar(xt - w / 2 - 0.02, rtt_pf, w, color=PAL["grey_fill"], edgecolor=PAL["ink"], linewidth=0.55, label="Default PF")
    ax_a.bar(xt + w / 2 + 0.02, rtt_af, w, color=PAL["blue"], edgecolor=PAL["ink"], linewidth=0.55, label="Weights (0.80, 0.78)")
    for idx in range(len(xt)):
        ax_a.text(xt[idx] - w / 2 - 0.02, rtt_pf[idx] + 45.0, f"{rtt_pf[idx]:.1f}",
                  ha="center", va="bottom", fontsize=7.2, color=PAL["ink"])
        ax_a.text(xt[idx] + w / 2 + 0.02, rtt_af[idx] + 45.0, f"{rtt_af[idx]:.1f}",
                  ha="center", va="bottom", fontsize=7.2, color=PAL["ink"])
    ax_a.set_xticks(xt)
    ax_a.set_xticklabels(["Trial 1", "Trial 2", "Trial 3"])
    ax_a.set_xlabel("Paired 10 s dual-UE contention trials")
    ax_a.set_ylim(0, 2650)
    ax_a.set_ylabel("Agent median RTT (ms)")
    ax_a.set_axisbelow(True)
    ax_a.grid(axis="y", alpha=0.55)
    ax_a.legend(loc="upper right", frameon=True, fancybox=False, facecolor="white", edgecolor=PAL["line"], fontsize=6.9, borderpad=0.28)
    add_ieee_sublabel(ax_a, "(a)", y=-0.30)

    # Panel (b)
    ind_p50_trials = [t["e2_ind_lat_p50_us"] / 1000.0 for t in af_trials]
    ind_p95_trials = [t["e2_ind_lat_p95_us"] / 1000.0 for t in af_trials]
    assoc_coloc_trials = [t["summary"]["ctrl_assoc_ms"] for t in af_trials]
    add_coloc_trials = [t["summary"]["ctrl_ack_ms"] for t in af_trials]
    step_ms = c1["dynamic_gate"]["ctrl_steps"][0]["ack_ms"]
    assoc_rem = interop["summary"]["ctrl_assoc_ms"]
    add_rem = interop["summary"]["ctrl_ack_ms"]

    rows = [
        ("E42 ADD", [add_rem], PAL["slate"], "D"),
        ("E42 association", [assoc_rem], PAL["slate"], "D"),
        ("Local step ACK", [step_ms], PAL["host"], "s"),
        ("Local ADD ACK", add_coloc_trials, PAL["blue"], "o"),
        ("Local association", assoc_coloc_trials, PAL["blue"], "o"),
        ("Indication p95", ind_p95_trials, PAL["teal"], "^"),
        ("Indication p50", ind_p50_trials, PAL["teal"], "^"),
    ]
    y_pos = np.array([0, .88, 1.76, 2.99, 3.87, 4.75, 5.63])
    for y, (lbl, vals, col, mk) in zip(y_pos, rows):
        m = float(np.mean(vals))
        ax_b.hlines(y, 0, m, color=col, linewidth=1.15, alpha=0.65)
        if len(vals) > 1:
            ax_b.scatter(vals, [y] * len(vals), color="white", edgecolor=col, s=14, linewidth=0.8, zorder=3)
        ax_b.plot(m, y, marker=mk, color=col, markersize=4.8, markeredgecolor=PAL["ink"], markeredgewidth=0.45, zorder=4)
        fmt = f"{m:.2f}"
        ax_b.text(max(vals) + 0.24, y, fmt, va="center", ha="left", fontsize=7.1, color=PAL["ink"])

    ax_b.axhline(2.375, color=PAL["slate"], linestyle=(0, (4, 3)), linewidth=.65)
    ax_b.text(7.48, 5.64, "Three trials", ha="right", va="center", fontsize=7.1, color=PAL["line"])
    ax_b.text(7.48, 1.76, "Single checks", ha="right", va="center", fontsize=7.1, color=PAL["line"])
    ax_b.set_yticks(y_pos)
    ax_b.set_yticklabels([r[0] for r in rows], fontsize=7.1)
    ax_b.set_xlim(0, 7.6)
    ax_b.set_ylim(-0.55, 6.20)
    ax_b.set_xlabel("Control-path latency (ms)")
    ax_b.grid(axis="x", alpha=0.55)
    add_ieee_sublabel(ax_b, "(b)", y=-0.30)

    # Panel (c)
    pf_arm = c2["arms"]["pf"]["agent"]
    af_arm = c2["arms"]["afsc"]["agent"]
    pf_s = pf_arm["summary"]
    af_s = af_arm["summary"]
    pf_e2e_s = pf_s["mean_e2e_ms"] / 1000.0
    af_e2e_s = af_s["mean_e2e_ms"] / 1000.0
    pf_gpu_s = pf_s["mean_gpu_ms"] / 1000.0
    af_gpu_s = af_s["mean_gpu_ms"] / 1000.0
    pf_res_s = pf_e2e_s - pf_gpu_s
    af_res_s = af_e2e_s - af_gpu_s
    pf_max_s = max(t["e2e_ms"] for t in pf_arm["tasks"]) / 1000.0
    af_max_s = max(t["e2e_ms"] for t in af_arm["tasks"]) / 1000.0
    pf_ok = sum(1 for t in pf_arm["tasks"] if t["on_time"] and t["passed"])
    af_ok = sum(1 for t in af_arm["tasks"] if t["on_time"] and t["passed"])
    n_wf = len(pf_arm["tasks"])


    # The stacked means and the maximum use the same time scale.
    xe = np.array([0.0, 1.0])
    means, peaks = [pf_e2e_s, af_e2e_s], [pf_max_s, af_max_s]
    inference, residual = [pf_gpu_s, af_gpu_s], [pf_res_s, af_res_s]
    if not (n_wf and pf_ok == af_ok == n_wf == len(af_arm["tasks"])):
        raise ValueError("The archived sequential cohorts changed")
    if max(peaks) > 6.5:
        raise ValueError("Check the upper limit of the time panel")
    ax_c.bar(xe, inference, .55, color=PAL["host"], edgecolor=PAL["ink"],
             linewidth=.55, label="Inference")
    ax_c.bar(xe, residual, .55, bottom=inference, color=PAL["teal_fill"], edgecolor=PAL["ink"],
             linewidth=.55, label="Other")
    ax_c.plot(xe, peaks, linestyle="none", marker="D", color=PAL["red"], markersize=4.8,
              markeredgecolor=PAL["ink"], markeredgewidth=.45, label="Maximum", zorder=5)
    for x, top, gpu, rest in zip(xe, peaks, inference, residual):
        ax_c.text(x, gpu/2, f"{gpu/(gpu+rest):.1%}", ha="center", va="center", fontsize=7.3, color="white")
        ax_c.text(x, gpu + rest/2, f"{rest/(gpu+rest):.1%}", ha="center", va="center", fontsize=7.1, color=PAL["ink"])
        ax_c.text(x, top+.44, f"{top:.2f}", ha="center", va="bottom", fontsize=7.1, color=PAL["ink"])
    ax_c.set_xticks(xe, [f"PF with replay\nMean {means[0]:.2f} s", f"Combined\nMean {means[1]:.2f} s"], fontsize=7.5)
    ax_c.set_xlim(-.53,1.53)
    ax_c.set_ylim(0,8.0)
    ax_c.set_yticks([0,2,4,6,8])
    ax_c.set_ylabel("Workflow time (s)")
    ax_c.set_axisbelow(True)
    ax_c.grid(axis="y", alpha=.55)
    ax_c.yaxis.get_gridlines()[-1].set_visible(False)
    hands, labels = ax_c.get_legend_handles_labels()
    order = [labels.index(k) for k in ("Inference","Other","Maximum")]
    ax_c.legend([hands[k] for k in order], [labels[k] for k in order],
                loc="upper center",bbox_to_anchor=(.5,1.055),ncol=3,frameon=False,
                fontsize=7.2,columnspacing=.88,handlelength=1.2,handletextpad=.4,borderaxespad=0)
    add_ieee_sublabel(ax_c, "(c)", y=-.34)

    # Panel (d)
    bg_c2 = c2["bg_measured_udp"]
    bg_pf_c2 = bg_c2["pf"]["mbps_rx"]
    bg_af_c2 = bg_c2["afsc"]["mbps_rx"]

    xd = np.array([0.0, 1.15])
    wb = 0.34
    ax_d.bar(xd - wb / 2 - 0.02, [bg_pf_c1, bg_pf_c2], wb, color=PAL["grey_fill"], edgecolor=PAL["ink"], linewidth=0.55, label="Default PF")
    ax_d.bar(xd + wb / 2 + 0.02, [bg_af_c1, bg_af_c2], wb, color=PAL["red"], edgecolor=PAL["ink"], linewidth=0.55, label="Prioritized agent")

    ax_d.text(xd[0] - wb / 2 - 0.02, bg_pf_c1 + 0.14, f"{bg_pf_c1:.2f}", ha="center", va="bottom", fontsize=7.1, color=PAL["ink"])
    ax_d.text(xd[0] + wb / 2 + 0.02, bg_af_c1 + 0.14, f"{bg_af_c1:.2f}", ha="center", va="bottom", fontsize=7.1, color=PAL["ink"])
    ax_d.text(xd[1] - wb / 2 - 0.02, bg_pf_c2 + 0.14, f"{bg_pf_c2:.2f}", ha="center", va="bottom", fontsize=7.1, color=PAL["ink"])
    ax_d.text(xd[1] + wb / 2 + 0.02, bg_af_c2 + 0.14, f"{bg_af_c2:.2f}", ha="center", va="bottom", fontsize=7.1, color=PAL["ink"])

    ax_d.set_xticks(xd)
    ax_d.set_xticklabels(["Dual-UE\ncontention", "5G-routed\nworkflows"], fontsize=7.5)
    ax_d.set_xlim(-0.55, 1.70)
    ax_d.set_ylim(0, 6.75)
    ax_d.set_yticks([0, 1, 2, 3, 4, 5])
    ax_d.set_ylabel("Background goodput (Mbit/s)")
    ax_d.set_axisbelow(True)
    ax_d.grid(axis="y", alpha=0.55)
    ax_d.legend(loc="upper center", bbox_to_anchor=(0.50, 1.055), borderaxespad=0,ncol=2, frameon=False, fancybox=False,
                facecolor="white", edgecolor=PAL["line"], fontsize=7.2, columnspacing=1, handlelength=1.4,handletextpad=.4)
    add_ieee_sublabel(ax_d, "(d)", y=-0.34)

    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.directory.exists():
        parser.error("Choose a new output folder")
    setup_style()
    fig = make_figure(load_records(args.archive))
    args.directory.mkdir(parents=True)
    target = args.directory / "fig6_testbed_results.pdf"
    fig.savefig(target, bbox_inches="tight", pad_inches=0.03, metadata={"CreationDate":None})
    plt.close(fig)
    print(target)
