"""Poster-only figure: the cube view before and after the repair (two panels, large type).

Usage: python scripts/make_poster_figures.py <XP-Cube/etude2/article> <poster/figures>
"""
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ART, OUT = sys.argv[1], sys.argv[2]
BLUE, TEAL, VIOLET, INK = "#3b6fd4", "#19a88f", "#7a5bd6", "#1f2933"
plt.rcParams.update({
    "font.family": "STIXGeneral", "mathtext.fontset": "stix", "font.size": 9.5, "axes.titlesize": 10.5,
    "axes.labelsize": 9.5, "xtick.labelsize": 9, "ytick.labelsize": 9, "legend.fontsize": 9.5,
    "axes.edgecolor": "#5b6470", "axes.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e3e7ec", "grid.linewidth": 0.5, "axes.axisbelow": True,
    "xtick.color": "#5b6470", "ytick.color": "#5b6470", "text.color": INK, "axes.labelcolor": INK,
    "legend.frameon": False, "pdf.fonttype": 42, "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})
kinds = [("A", "Members used by the repair", BLUE, "o", 30), ("X", "Crossings", VIOLET, "^", 36), ("R", "Members never used", TEAL, "s", 26)]
fig, axes = plt.subplots(1, 2, figsize=(6.6, 2.75), sharey=True)
for ax, (pol, title) in zip(axes, [("Platt", "Global recalibration (Platt)"), ("CMC", "Cube-aware repair (CMC)")]):
    with open(os.path.join(ART, "gen", f"funnel_comma_LR-lin_{pol}.csv"), encoding="utf-8") as f:
        r = list(csv.DictReader(f))
    ax.axhspan(-1.96, 1.96, color="#eef2f7", zorder=0)
    ax.axhline(0, color="#9aa3ad", lw=0.5)
    for k, lab, col, mk, s in kinds:
        sub = [q for q in r if q["kind"] == k]
        ax.scatter([float(q["E"]) for q in sub], [float(q["z"]) for q in sub], s=s, color=col, marker=mk,
                   edgecolor="white", lw=0.5, label=lab, zorder=3)
    nf = sum(int(float(q["flag"])) for q in r)
    ax.set_title(title)
    ax.text(0.97, 0.95, f"{nf} of {len(r)} cells flagged", transform=ax.transAxes, ha="right", va="top", fontsize=9.5,
            fontweight="bold", bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#cfd6de", lw=0.6))
    ax.set_xscale("log")
    ax.set_xlim(4, 500)
    ax.set_ylim(-17, 17)
    ax.set_xticks([5, 10, 50, 100, 500])
    ax.set_xticklabels(["5", "10", "50", "100", "500"])
    ax.minorticks_off()
    ax.set_xlabel("Expected leavers in the cell (log scale)")
axes[0].set_ylabel(r"Discrepancy $z_c$")
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", bbox_to_anchor=(0.5, 0.98), ncol=3, columnspacing=1.4, handletextpad=0.2)
fig.subplots_adjust(wspace=0.06)
fig.savefig(os.path.join(OUT, "funnel2.pdf"))
print("wrote funnel2")
