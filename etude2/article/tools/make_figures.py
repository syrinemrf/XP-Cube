"""Figures of the article, drawn with matplotlib from the files of gen/ (written by tables.py).

Usage: python tools/make_figures.py [article_dir]     Output: figures/*.pdf
"""
import csv
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ART = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
GEN, OUT = os.path.join(ART, "gen"), os.path.join(ART, "figures")
os.makedirs(OUT, exist_ok=True)

BLUE, TEAL, VIOLET, GREY, INK = "#3b6fd4", "#19a88f", "#7a5bd6", "#8c96a3", "#1f2933"
COL, TEXT = 3.5, 7.16          # IEEE column and text widths (inches)
plt.rcParams.update({
    "font.family": "STIXGeneral", "mathtext.fontset": "stix", "font.size": 8, "axes.titlesize": 8.5,
    "axes.labelsize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "legend.fontsize": 7.5,
    "axes.edgecolor": "#5b6470", "axes.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e3e7ec", "grid.linewidth": 0.5, "axes.axisbelow": True,
    "xtick.color": "#5b6470", "ytick.color": "#5b6470", "text.color": INK, "axes.labelcolor": INK,
    "xtick.major.width": 0.5, "ytick.major.width": 0.5, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    "legend.frameon": False, "pdf.fonttype": 42, "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})


def rows(name):
    with open(os.path.join(GEN, name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".pdf"))
    plt.close(fig)
    print("wrote", name)


def fig_dispersion():
    """Cell-level dispersion on the recalibration levels, read from the table of the article."""
    data, cur = {}, None
    for line in open(os.path.join(GEN, "tab_reel_main.tex"), encoding="utf-8"):
        c = [x.strip() for x in line.rstrip().rstrip("\\").split("&")]
        if len(c) < 9:
            continue
        cur = c[0].replace("\\_", "_") or cur
        data.setdefault(cur, {})[c[1]] = float(c[5])
    order = sorted(data, key=lambda d: -data[d]["LR-lin + Platt"])
    fig, ax = plt.subplots(figsize=(COL, 2.25))
    ax.axvline(1, color=INK, lw=0.7, ls=(0, (4, 3)))
    for i, d in enumerate(order):
        a, b, r = data[d]["LR-lin + Platt"], data[d]["LR-lin + CMC"], data[d]["LR-cat (retrained)"]
        ax.plot([a, b], [i, i], color="#c5ccd6", lw=1.6, zorder=1, solid_capstyle="round")
        ax.scatter([r], [i], s=30, facecolor="white", edgecolor=GREY, lw=1.1, zorder=2, label="LR-cat (retrained)" if i == 0 else None)
        ax.scatter([a], [i], s=34, color=BLUE, zorder=3, edgecolor="white", lw=0.6, label="LR-lin + Platt" if i == 0 else None)
        ax.scatter([b], [i], s=34, color=TEAL, zorder=3, edgecolor="white", lw=0.6, marker="D", label="LR-lin + CMC" if i == 0 else None)
        if a / b > 1.6:
            ax.annotate(f"{a:.1f}", (a, i), xytext=(5, 0), textcoords="offset points", va="center", fontsize=7.5)
            ax.annotate(f"{b:.2f}", (b, i), xytext=(0, 6), textcoords="offset points", ha="center", fontsize=7.5)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([d.replace(" (real)", "") for d in order])
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set_xlim(0.7, 45)
    ax.set_xticks([1, 2, 5, 10, 20])
    ax.set_xticklabels(["1", "2", "5", "10", "20"])
    ax.minorticks_off()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(r"Cell-level dispersion $\varphi_{\mathcal{A}}$ (log scale; 1 = calibrated)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.42, 1.0), ncol=3, columnspacing=1.0, handletextpad=0.2)
    save(fig, "dispersion")


def fig_oof():
    d = [3.75, -3.75, 0, 1.25, -1.25]
    fig, ax = plt.subplots(figsize=(COL, 1.75))
    x = list(range(1, 6))
    ax.bar(x, d, width=0.62, color=BLUE)
    ax.bar([6.3], [0.0], width=0.62, color=TEAL)
    ax.plot([5.99, 6.61], [0, 0], color=TEAL, lw=3, solid_capstyle="butt")
    for xi, v in zip(x + [6.3], d + [0]):
        ax.annotate(f"{v:+.2f}" if v else "0", (xi, v), xytext=(0, 3 if v >= 0 else -3), textcoords="offset points",
                    ha="center", va="bottom" if v >= 0 else "top", fontsize=7.5)
    ax.axhline(0, color=INK, lw=0.6)
    ax.set_xticks(x + [6.3])
    ax.set_xticklabels(["1", "2", "3", "4", "5", "pooled"])
    ax.set_ylim(-5.4, 5.4)
    ax.set_xlabel("Fold $k$")
    ax.set_ylabel(r"$O_{c,k}-E_{c,k}$")
    ax.grid(axis="x", visible=False)
    save(fig, "oof")


def fig_funnel():
    fig, axes = plt.subplots(1, 3, figsize=(TEXT, 2.3), sharey=True)
    kinds = [("A", r"Levels $\mathcal{A}$", BLUE, "o", 15), ("X", "Crossings $X$", VIOLET, "^", 19), ("R", "Reserved $R$", TEAL, "s", 13)]
    for ax, pol in zip(axes, ["Platt", "CMC", "MCB"]):
        r = rows(f"funnel_comma_LR-lin_{pol}.csv")
        ax.axhspan(-1.96, 1.96, color="#eef2f7", zorder=0)
        ax.axhline(0, color="#9aa3ad", lw=0.5)
        for k, lab, col, mk, s in kinds:
            sub = [q for q in r if q["kind"] == k]
            ax.scatter([float(q["E"]) for q in sub], [float(q["z"]) for q in sub], s=s, color=col, marker=mk,
                       edgecolor="white", lw=0.4, label=lab, zorder=3)
        nf = sum(int(float(q["flag"])) for q in r)
        ax.set_title(f"LR-lin + {pol}")
        ax.text(0.97, 0.95, f"{nf} of {len(r)} cells flagged", transform=ax.transAxes, ha="right", va="top", fontsize=7.5,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#cfd6de", lw=0.5))
        ax.set_xscale("log")
        ax.set_xlim(4, 500)
        ax.set_ylim(-17, 17)
        ax.set_xticks([5, 10, 50, 100, 500])
        ax.set_xticklabels(["5", "10", "50", "100", "500"])
        ax.minorticks_off()
        ax.set_xlabel("Expected departures $E_c$ (log scale)")
    axes[0].set_ylabel(r"$z_c=(O_c-E_c)/\sqrt{V_c}$")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", bbox_to_anchor=(0.5, 0.97), ncol=3, columnspacing=1.6, handletextpad=0.2)
    fig.subplots_adjust(wspace=0.07)
    save(fig, "funnel")


def fig_bars():
    r = rows("bars_sim.csv")
    ser = [("platt", "Platt", BLUE), ("cmc", "CMC", TEAL), ("mcb", "MCB", VIOLET), ("retrain", "Retrained LR-cat", "#b9c0c9")]
    panels = [("ibm", "IBM HR (100 replications)"), ("comma", "HR_comma_sep (30 replications)"), ("saudi", "Saudi (30 replications)")]
    fig, axes = plt.subplots(1, 3, figsize=(TEXT, 2.15), gridspec_kw={"width_ratios": [5, 3, 3]})
    for ax, (key, title) in zip(axes, panels):
        sub = [q for q in r if q["data"] == key]
        for j, (c, lab, col) in enumerate(ser):
            ax.bar([i + (j - 1.5) * 0.19 for i in range(len(sub))], [float(q[c]) for q in sub], width=0.17, color=col, label=lab)
        ax.set_xticks(range(len(sub)))
        ax.set_xticklabels([q["world"] for q in sub])
        ax.set_title(title)
        ax.grid(axis="x", visible=False)
        ax.tick_params(axis="x", length=0)
    axes[0].set_ylabel(r"True cell error $\mathrm{TCE}_{\mathcal{A}}$ (points)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", bbox_to_anchor=(0.5, 0.98), ncol=4, columnspacing=1.6, handlelength=1.2, handletextpad=0.4)
    fig.subplots_adjust(wspace=0.2)
    save(fig, "bars")


def fig_roc():
    fig, axes = plt.subplots(1, 3, figsize=(4.9, 1.95), sharey=True)
    ser = [("LR-lin", BLUE, "-"), ("LR-cat", TEAL, (0, (4, 2))), ("GBM", VIOLET, (0, (1, 1.5)))]
    for ax, (key, title) in zip(axes, [("ibm", "IBM HR"), ("comma", "HR_comma_sep"), ("saudi", "Saudi (real survey)")]):
        ax.plot([0, 1], [0, 1], color="#b9c0c9", lw=0.6, ls=(0, (4, 3)))
        for m, col, ls in ser:
            q = rows(f"roc_{key}_{m}_none.csv")
            ax.plot([float(a["fpr"]) for a in q], [float(a["tpr"]) for a in q], color=col, lw=1.3, ls=ls, label=m)
        ax.set_title(title)
        ax.set_xlabel("False positive rate")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.005)
        ax.set_aspect("equal"); ax.set_xticks([0, 0.5, 1]); ax.set_xticklabels(["0", "0.5", "1"])
    axes[0].set_ylabel("True positive rate")
    axes[-1].legend(loc="lower right", handlelength=1.8)
    fig.subplots_adjust(wspace=0.1)
    save(fig, "roc")


def fig_scale():
    r = rows("bench_scale.csv")
    x = [float(q["rows"]) for q in r]
    ser = [("FULL_DB", "Full database", INK, "o", "-"), ("FULL_SANS_PRED", "Descriptive measure group (no ML)", BLUE, "s", "-"),
           ("FULL_PRED", "Predictive measure group", VIOLET, "^", "-"), ("INCR_PRED", "Refresh of the predictive partition", TEAL, "D", (0, (4, 2))),
           ("UPDATE_DIMS", "Dimensions update", GREY, "o", (0, (1, 1.5)))]
    fig, ax = plt.subplots(figsize=(3.6, 2.5))
    for c, lab, col, mk, ls in ser:
        ax.plot(x, [float(q[c]) for q in r], color=col, marker=mk, ms=3.8, lw=1.3, ls=ls, label=lab, markeredgecolor="white", markeredgewidth=0.4)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Fact rows (employees × replication factor)")
    ax.set_ylabel("Processing time (ms, median)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.24), ncol=2, columnspacing=1.0)
    save(fig, "scale")


def fig_olap():
    """Warm response time against the fact-table size: line = median over the operations, band = their range."""
    r = [x for x in rows("olap_bench.csv") if x["phase"] == "chaud"]
    fig, ax = plt.subplots(figsize=(COL, 2.35))
    names = {"SQL": "SQL, row store", "SQL-CS": "SQL, columnstore index", "MDX": "MDX on the cube"}
    for eng, col, mk in (("SQL", BLUE, "o"), ("SQL-CS", VIOLET, "s"), ("MDX", TEAL, "D")):
        xs = sorted({int(x["rows"]) for x in r})
        per = [[float(x["median"]) for x in r if x["engine"] == eng and int(x["rows"]) == n] for n in xs]
        med = [sorted(v)[len(v) // 2] for v in per]
        ax.fill_between(xs, [min(v) for v in per], [max(v) for v in per], color=col, alpha=0.16, lw=0)
        ax.plot(xs, med, color=col, lw=1.6, marker=mk, ms=4.5, mec="white", mew=0.6, label=names[eng])
        ax.annotate(f"{med[-1]:.0f} ms" if med[-1] >= 10 else f"{med[-1]:.1f} ms", (xs[-1], med[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=7.5, color=col)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(1000, xs[-1] * 4.5)
    ax.set_xticks(xs)
    ax.set_xticklabels(["1.47 million" if n >= 1e6 else f"{n:,}" for n in xs])
    ax.minorticks_off()
    ax.set_yticks([1, 10, 100, 1000])
    ax.set_yticklabels(["1", "10", "100", "1,000"])
    ax.set_xlabel("Fact rows")
    ax.set_ylabel("Response time (ms)")
    ax.legend(loc="upper left", handlelength=1.6)
    save(fig, "olap")


for f in (fig_dispersion, fig_oof, fig_funnel, fig_bars, fig_roc, fig_scale, fig_olap):
    f()
