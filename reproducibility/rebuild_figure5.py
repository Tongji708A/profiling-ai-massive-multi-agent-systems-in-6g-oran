"""Rebuild Fig. 5 from the archived population grid and paired regional summaries.

Use the original AFS-Research archive or the private reviewer ZIP as input.
For the original typesetting use Matplotlib 3.10.9, NumPy 2.2.6 and Times New Roman.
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


RECORDS = {
    "fig5.json": "71208253a64d1ff36b50db46d55347f5d32a3dccc951a7bdd0a29217fe56ee82",
    "fig5-regions.json": "c28fbb42c48799d39d6ce29b696bbafd06cb11c12aa2a4a6af48521bf8cca3aa",
}


def read_inputs(path):
    def parse(z):
        for filename, sha in RECORDS.items():
            data = z.read("AFS-Research-0.5.0/data/reference/" + filename)
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError("Unexpected archived input in " + filename)
            yield json.loads(data)
    with zipfile.ZipFile(path) as package:
        key = "afs-review/evidence/AFS-Research-0.5.0.zip"
        if key not in package.namelist():
            return tuple(parse(package))
        with zipfile.ZipFile(io.BytesIO(package.read(key))) as archive:
            return tuple(parse(archive))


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


def figure(pts_raw, reg_raw):
    """Keep all 161 population levels in the first two panels."""
    pts = pts_raw["points"]
    ns = np.array(sorted(int(k) for k in pts.keys()), dtype=int)
    assert len(ns) == 161 and ns[0] == 100 and ns[-1] == 260, "Unexpected N grid"

    # Row 1 data: all 3 arms from gate_control_points_r1_30seeds.json
    ul_tdd = np.array([pts[str(n)]["tdd_final_tdd_ratio"] for n in ns])
    ul_gate = np.array([pts[str(n)]["tdd_joint_final_tdd_ratio"] for n in ns])
    ul_full = np.array([pts[str(n)]["full_final_tdd_ratio"] for n in ns])

    dt_tdd = np.array([pts[str(n)]["tdd-baseline_mean_total_ms"] for n in ns])
    dt_tdd_lo = np.array([pts[str(n)]["tdd-baseline_mean_total_ms_lo"] for n in ns])
    dt_tdd_hi = np.array([pts[str(n)]["tdd-baseline_mean_total_ms_hi"] for n in ns])

    dt_gate = np.array([pts[str(n)]["tdd_joint-baseline_mean_total_ms"] for n in ns])
    dt_gate_lo = np.array([pts[str(n)]["tdd_joint-baseline_mean_total_ms_lo"] for n in ns])
    dt_gate_hi = np.array([pts[str(n)]["tdd_joint-baseline_mean_total_ms_hi"] for n in ns])

    dt_full = np.array([pts[str(n)]["full-baseline_mean_total_ms"] for n in ns])
    dt_full_lo = np.array([pts[str(n)]["full-baseline_mean_total_ms_lo"] for n in ns])
    dt_full_hi = np.array([pts[str(n)]["full-baseline_mean_total_ms_hi"] for n in ns])

    # Regional means average populations within seeds.
    trans = reg_raw["fig5"]["trans"]
    sat = reg_raw["fig5"]["sat"]
    dl = reg_raw["fig5"]["DL"]

    fig = plt.figure(figsize=(7.16, 3.72))
    gs = GridSpec(2, 2, figure=fig, height_ratios=[1.43, 0.70], hspace=0.74, wspace=0.29)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[1, 0])
    ax_d = fig.add_subplot(gs[1, 1])

    # Panel (a). Final uplink share by population.
    ax_a.axvspan(180, 260, color=PAL["sat_bg"], zorder=0)
    ax_a.axvline(180, color=PAL["slate"], linestyle="--", linewidth=0.75, zorder=1)
    h_base = ax_a.axhline(0.20, color=PAL["line"], linestyle=":", linewidth=0.90, zorder=2, label="Fixed baseline (20%)")
    (h_ung,) = ax_a.plot(ns, ul_tdd, color=PAL["red"], linestyle="--", linewidth=1.30, zorder=3, label="Unguarded TDD")
    (h_gat,) = ax_a.plot(ns, ul_gate, color=PAL["blue"], linestyle="-", linewidth=1.40, zorder=4, label="Bottleneck-gated")
    (h_ful,) = ax_a.plot(ns, ul_full, color=PAL["teal"], linestyle="-.", linewidth=1.15, zorder=5, label="Reference gate + context")

    sat_tdd_ul = sat["tdd|final_tdd_ratio"][0]
    sat_gat_ul = sat["default|final_tdd_ratio"][0]
    ax_a.text(140, 0.456, "Transition (100\u2013179)", ha="center", va="top", fontsize=7.2, color=PAL["line"])
    ax_a.text(220, 0.456, "GPU-saturated (180\u2013260)", ha="center", va="top", fontsize=7.2, color=PAL["line"])
    # This is the mean of the saturated range, not the right-most population.
    for series, value in [(ul_tdd, sat_tdd_ul), (ul_gate, sat_gat_ul)]:
        if not np.isclose(np.mean(series[ns >= 180]), value, atol=1e-5):
            raise ValueError("The regional annotation and population series disagree")
    ax_a.text(
        220, 0.282,
        f"Mean for 180–260 agents\nGated {sat_gat_ul:.1%}\nUnguarded {sat_tdd_ul:.1%}",
        ha="center", va="center", fontsize=7.0, color=PAL["ink"],
        bbox=dict(boxstyle="square,pad=0.22", facecolor="white", edgecolor=PAL["guide"], linewidth=0.55),
    )
    y_a_min = min(0.18, float(np.min([ul_tdd.min(), ul_gate.min(), ul_full.min()])) - 0.015)
    y_a_max = max(0.468, float(np.max([ul_tdd.max(), ul_gate.max(), ul_full.max()])) + 0.03)
    ax_a.set_xlim(100, 260)
    ax_a.set_ylim(y_a_min, y_a_max)
    ax_a.set_xticks([100, 140, 180, 220, 260])
    ax_a.set_yticks([0.20, 0.25, 0.30, 0.35, 0.40, 0.45])
    ax_a.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=0))
    ax_a.set_xlabel(r"Agent population $N_{\mathrm{agent}}$")
    ax_a.set_ylabel("Final UL TDD share")
    ax_a.grid(True, alpha=0.55)
    add_ieee_sublabel(ax_a, "(a)", y=-0.30)

    # ---- Panel (b): Paired E2E latency change vs fixed 0.20 (ALL 3 ARMS, full intervals) ----
    ax_b.axvspan(180, 260, color=PAL["sat_bg"], zorder=0)
    ax_b.axvline(180, color=PAL["slate"], linestyle="--", linewidth=0.75, zorder=1)
    ax_b.axhline(0.0, color=PAL["line"], linestyle=":", linewidth=0.90, zorder=2)

    ax_b.fill_between(ns, dt_tdd_lo, dt_tdd_hi, color=PAL["red"], alpha=0.12, zorder=2, linewidth=0)
    ax_b.fill_between(ns, dt_gate_lo, dt_gate_hi, color=PAL["blue"], alpha=0.14, zorder=2, linewidth=0)
    ax_b.fill_between(ns, dt_full_lo, dt_full_hi, color=PAL["teal"], alpha=0.11, zorder=2, linewidth=0)
    ax_b.plot(ns, dt_tdd, color=PAL["red"], linestyle="--", linewidth=1.15, zorder=3)
    ax_b.plot(ns, dt_gate, color=PAL["blue"], linestyle="-", linewidth=1.30, zorder=4)
    ax_b.plot(ns, dt_full, color=PAL["teal"], linestyle="-.", linewidth=1.10, zorder=5)

    # Assert strict zero clipping across all means and 95% CI endpoints
    all_lo = float(np.min([dt_tdd_lo.min(), dt_gate_lo.min(), dt_full_lo.min()]))
    all_hi = float(np.max([dt_tdd_hi.max(), dt_gate_hi.max(), dt_full_hi.max()]))
    y_b_min = min(-35.0, np.floor(all_lo - 2.0))
    y_b_max = max(16.0, np.ceil(all_hi + 3.5))
    assert y_b_min < all_lo and y_b_max > all_hi, f"Panel (b) clipped: [{all_lo}, {all_hi}]"

    tr_tdd_ms = trans["tdd-baseline|mean_total_ms"][0]
    tr_gat_ms = trans["default-baseline|mean_total_ms"][0]
    sat_q_s = sat["baseline|mean_gpu_queue_ms"][0] / 1000.0
    sat_tot_s = sat["baseline|mean_total_ms"][0] / 1000.0
    sat_q_pct = 100.0 * sat_q_s / sat_tot_s

    ax_b.text(140, y_b_max - 1.2, "Transition (100\u2013179)", ha="center", va="top", fontsize=7.2, color=PAL["line"])
    ax_b.text(220, y_b_max - 1.2, "GPU-saturated (180\u2013260)", ha="center", va="top", fontsize=7.2, color=PAL["line"])
    ax_b.text(
        139, 7.0,
        f"Gated {tr_gat_ms:.1f} ms\nUnguarded {tr_tdd_ms:.1f} ms".replace("-", "\u2212"),
        ha="center", va="center", fontsize=6.8, color=PAL["ink"],
        bbox=dict(boxstyle="square,pad=0.20", facecolor="white", edgecolor=PAL["guide"], linewidth=0.55),
    )
    ax_b.text(
        220, -21.5,
        f"Baseline GPU wait\n{sat_q_s:.2f} s ({sat_q_pct:.1f}%)",
        ha="center", va="center", fontsize=6.9, color=PAL["ink"],
        bbox=dict(boxstyle="square,pad=0.20", facecolor="white", edgecolor=PAL["guide"], linewidth=0.55),
    )
    ax_b.set_xlim(100, 260)
    ax_b.set_ylim(y_b_min, y_b_max)
    ax_b.set_xticks([100, 140, 180, 220, 260])
    ax_b.set_yticks([-30, -20, -10, 0, 10])
    ax_b.set_xlabel(r"Agent population $N_{\mathrm{agent}}$")
    ax_b.set_ylabel(r"E2E $\Delta L$ vs. fixed 20% (ms)")
    ax_b.grid(True, alpha=0.55)
    add_ieee_sublabel(ax_b, "(b)", y=-0.30)

    # Shared sharp-corner legend centered above Row 1
    fig.legend(
        handles=[h_ung, h_gat, h_ful, h_base],
        loc="upper center",
        bbox_to_anchor=(0.50, 0.995),
        ncol=4,
        frameon=True,
        fancybox=False,
        facecolor="white",
        edgecolor=PAL["line"],
        framealpha=1.0,
        fontsize=7.4,
        columnspacing=1.0,
        handlelength=1.9,
        borderpad=0.32,
    )

    # Small mean ticks and open caps leave the short intervals visible at print size.
    def draw_pair(ax, values, labels, endpoint_labels, colors, breaks, limits):
        for y, interval, lab, color, left, offset in zip(
                [1, 0], values, endpoint_labels, colors, breaks, [4.8, 4.8]):
            mean, lo, hi = interval
            if not limits[0] < lo < mean < hi < limits[1]:
                raise ValueError("Confidence interval outside the plotted range")
            ax.plot([lo, hi], [y, y], lw=1, color=color, zorder=3)
            ax.vlines([lo, hi], y-.155, y+.155, lw=.85, color=color, zorder=3)
            ax.vlines(mean, y-.095, y+.095, lw=.90, color=PAL["ink"], zorder=4)
            ax.annotate(lab, (lo if left else hi, y), xytext=(-offset if left else offset, 0),
                        textcoords="offset points", ha="right" if left else "left",
                        va="center", fontsize=7.2, linespacing=1.12, color=PAL["ink"])
        ax.set_xlim(*limits)
        ax.set_yticks([1, 0], labels, fontsize=7.8)
        ax.set_ylim(-.53, 1.53)
        ax.grid(axis="x", alpha=.48)
        ax.set_axisbelow(True)

    def label(vals, pct=False):
        m, lo, hi = vals
        point = f"{m:.1f}%" if pct else f"{m:+.1f}"
        return f"{point} [{lo:.1f}, {hi:.1f}]"

    # Downlink sensitivity and admission use separate populations and denominators.
    dl_ung = dl["tdd-baseline|mean_total_ms"]
    dl_gat = dl["default-baseline|mean_total_ms"]
    ax_c.axvline(0, color=PAL["line"], linestyle=":", linewidth=.8)
    draw_pair(ax_c, [dl_ung, dl_gat], ["Unguarded", "Gated"],
              [label(dl_ung), label(dl_gat)], [PAL["red"], PAL["blue"]], [True, False], (-5, 120))
    ax_c.set_xticks([0,20,40,60,80,100,120])
    ax_c.set_title("Downlink-heavy traffic, 100–200 agents", pad=4.5, fontsize=7.8)
    ax_c.set_xlabel("Change in mean latency vs. fixed 20% (ms)")
    add_ieee_sublabel(ax_c, "(c)", y=-.60)

    adv = [100 * x for x in sat["tdd_joint-None|attainment"]]
    enf = [100 * x for x in sat["tdd_joint_enforced-None|attainment"]]
    offers = [sat[p + "|cohort_generated"][0] for p in
              ("tdd_joint-None", "tdd_joint_enforced-None")]
    blocked = 100 * sat["tdd_joint_enforced-None|blocking"][0]
    details = [label(adv, True) + f"\n{offers[0]:,.0f} offers, 0% blocked",
               label(enf, True) + f"\n{offers[1]:,.0f} offers, {blocked:.1f}% blocked"]
    draw_pair(ax_d, [adv, enf], ["Advisory", "Enforced"], details,
              [PAL["slate"], PAL["teal"]], [False, True], (0,100))
    ax_d.set_xticks([0,20,40,60,80,100])
    ax_d.set_title("Closed-loop arrivals, 180–260 agents, 60 s", pad=4.5, fontsize=7.8)
    ax_d.set_xlabel("Timely completion among all offers (%)")
    add_ieee_sublabel(ax_d, "(d)", y=-.60)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.directory.exists():
        parser.error("Choose a new output directory")
    setup_style()
    result = figure(*read_inputs(args.archive))
    args.directory.mkdir(parents=True)
    dest = args.directory / "fig4_r1_gate_control.pdf"
    result.savefig(dest, bbox_inches="tight", pad_inches=.035, metadata={"CreationDate": None})
    plt.close(result)
    print(dest)
