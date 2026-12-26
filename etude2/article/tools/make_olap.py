"""SQL versus MDX on the OLAP operations: statistics, tables and numbers of the article.

Reads data/benchmark_olap/ (written by scripts/22_benchmark_olap_sql_vs_mdx.ps1) and the query file
scripts/22_requetes_olap.json. Writes in gen/: olap_bench.csv (summary per scale, operation, engine and
phase), olap_tests.csv (ratios of medians with bootstrap intervals and Holm-adjusted rank tests),
tab_olap.tex (article), tab_olap_full.tex and tab_olap_cold.tex (supplement), olap_nums.tex (macros).

Usage: python tools/make_olap.py [article_dir]
"""
import csv
import glob
import json
import math
import os
import re
import sys

import numpy as np

ART = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.abspath(os.path.join(ART, "..", ".."))
SRC, GEN = os.path.join(ROOT, "data", "benchmark_olap"), os.path.join(ART, "gen")
ENGINES = ["SQL", "SQL-CS", "MDX"]
B, SEED = 2000, 20261226


def load():
    d = {}
    for path in sorted(glob.glob(os.path.join(SRC, "brut_x*.csv"))):
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                d.setdefault((int(r["echelle"]), r["op"], r["moteur"], r["phase"]), []).append(float(r["ms"]))
    return {k: np.array(v) for k, v in d.items()}


def mann_whitney(x, y):
    """Two-sided rank-sum test, normal approximation with tie correction."""
    n, m = len(x), len(y)
    v = np.concatenate([x, y])
    order = np.argsort(v, kind="mergesort")
    ranks = np.empty(n + m)
    sv = v[order]
    i = 0
    tie = 0.0
    while i < n + m:
        j = i
        while j + 1 < n + m and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        t = j - i + 1
        tie += t ** 3 - t
        i = j + 1
    u = ranks[:n].sum() - n * (n + 1) / 2
    var = n * m / 12 * ((n + m + 1) - tie / ((n + m) * (n + m - 1)))
    z = (u - n * m / 2) / math.sqrt(var) if var > 0 else 0.0
    return math.erfc(abs(z) / math.sqrt(2))


def holm(p):
    order = np.argsort(p)
    adj, run = np.empty(len(p)), 0.0
    for rank, i in enumerate(order):
        run = max(run, (len(p) - rank) * p[i])
        adj[i] = min(1.0, run)
    return adj


def num(v):
    """Milliseconds with a precision that follows the magnitude."""
    return "%.1f" % v if v < 100 else "{:,.0f}".format(v).replace(",", "\\,")


def main():
    d = load()
    if not d:
        raise SystemExit("no benchmark file in " + SRC)
    spec = json.load(open(os.path.join(ROOT, "scripts", "22_requetes_olap.json"), encoding="utf-8"))
    ops = spec["operations"]
    scales = sorted({k[0] for k in d})
    ver = []
    for path in sorted(glob.glob(os.path.join(SRC, "verification_x*.csv"))):
        with open(path, encoding="utf-8-sig") as f:
            ver += list(csv.DictReader(f))
    if {int(r["echelle"]) for r in ver} != set(scales) and not os.environ.get("OLAP_DRAFT"):
        raise SystemExit("verification files do not cover the same sizes as the timings")
    if not all(r["identique"] == "True" for r in ver):
        raise SystemExit("verification.csv reports different results between engines")

    # ---- summary -------------------------------------------------------------------------------
    S, out = {}, [["scale", "rows", "op", "label", "family", "engine", "phase", "n", "median", "q1", "q3", "p95"]]
    for (k, op, eng, ph), v in sorted(d.items()):
        q = np.percentile(v, [50, 25, 75, 95])
        S[(k, op, eng, ph)] = q
        o = next(x for x in ops if x["op"] == op)
        out.append([k, 1470 * k, op, o["label"], o["famille"], eng, ph, len(v)] + ["%.4f" % x for x in q])
    with open(os.path.join(GEN, "olap_bench.csv"), "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(out)

    # ---- tests: each SQL arm against MDX, warm runs --------------------------------------------
    rng = np.random.default_rng(SEED)
    T = []
    for k in scales:
        for o in ops:
            y = d[(k, o["op"], "MDX", "chaud")]
            for eng in ("SQL", "SQL-CS"):
                x = d[(k, o["op"], eng, "chaud")]
                bx = np.median(rng.choice(x, (B, len(x))), axis=1)
                by = np.median(rng.choice(y, (B, len(y))), axis=1)
                lo, hi = np.percentile(bx / by, [2.5, 97.5])
                T.append({"scale": k, "op": o["op"], "engine": eng, "ratio": np.median(x) / np.median(y),
                          "lo": lo, "hi": hi, "p": mann_whitney(x, y)})
    adj = holm(np.array([t["p"] for t in T]))
    for t, a in zip(T, adj):
        t["p_holm"] = a
    with open(os.path.join(GEN, "olap_tests.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scale", "op", "engine_vs_MDX", "ratio_of_medians", "ci_low", "ci_high", "p", "p_holm"])
        for t in T:
            w.writerow([t["scale"], t["op"], t["engine"], "%.4f" % t["ratio"], "%.4f" % t["lo"], "%.4f" % t["hi"],
                        "%.3g" % t["p"], "%.3g" % t["p_holm"]])

    # ---- query text: length and joins ----------------------------------------------------------
    def texts(o):
        sql = o["sql"].replace("{M}", spec["sql_M"]).replace("{F}", spec["sql_F"])
        mdx = o["mdx"].replace("{M0}", spec["mdx_M0"]).replace("{C}", "XP Cube DW")
        return sql, mdx
    Q = {o["op"]: (len(texts(o)[0]), len(texts(o)[1]), len(re.findall(r"\bJOIN\b", texts(o)[0]))) for o in ops}

    # ---- article table: smallest and largest scale ---------------------------------------------
    lo_k, hi_k = scales[0], scales[-1]

    def cells(k, op, ph="chaud"):
        m = [S[(k, op, e, ph)][0] for e in ENGINES]
        return [("\\textbf{%s}" if v == min(m) else "%s") % num(v) for v in m]
    lines, fam = [], None
    for o in ops:
        if fam is not None and o["famille"] != fam:
            lines.append("\\addlinespace[2pt]")
        fam = o["famille"]
        rows = next(r["lignes_sql"] for r in ver if r["op"] == o["op"] and int(r["echelle"]) == lo_k)
        lines.append(" & ".join([o["label"].replace(" x ", " $\\times$ ").replace("O - E", "$O-E$"), rows,
                                 str(Q[o["op"]][2]), str(Q[o["op"]][0]), str(Q[o["op"]][1])]
                                + cells(lo_k, o["op"]) + cells(hi_k, o["op"])) + " \\\\")
    open(os.path.join(GEN, "tab_olap.tex"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")

    # ---- poster table: every operation at the largest size -------------------------------------
    short = {"dice_dept_heures": "Dice on two dimensions", "cross_dept_niveau_heures": "Crossing of three dimensions",
             "cross_dept_jeu": "Crossing of two dimensions", "pivot_niveau_heures": "Pivot (rows and columns)",
             "calc_taux_poste": "Calculated rates and gap", "top5_poste_ecart": "Top 5 job roles by gap",
             "slice_sales_poste": "Slice, then job roles"}
    lines = [" & ".join([short.get(o["op"], o["label"])] + cells(hi_k, o["op"])) + " \\\\" for o in ops]
    open(os.path.join(GEN, "tab_olap_poster.tex"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")

    # ---- supplement tables ---------------------------------------------------------------------
    for name, ph in (("tab_olap_full.tex", "chaud"), ("tab_olap_cold.tex", "froid")):
        lines = []
        for k in scales:
            lines.append("\\multicolumn{4}{@{}l}{\\emph{%s fact rows}} \\\\" % "{:,}".format(1470 * k).replace(",", "\\,"))
            for o in ops:
                c = []
                for e in ENGINES:
                    q = S[(k, o["op"], e, ph)]
                    c.append("%s [%s--%s]" % (num(q[0]), num(q[1]), num(q[2])))
                lines.append(" & ".join([o["label"].replace(" x ", " $\\times$ ").replace("O - E", "$O-E$")] + c) + " \\\\")
            if k != scales[-1]:
                lines.append("\\addlinespace[3pt]")
        open(os.path.join(GEN, name), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")

    # ---- numbers quoted in the text ------------------------------------------------------------
    def rng_med(k, e, ph="chaud"):
        m = [S[(k, o["op"], e, ph)][0] for o in ops]
        return min(m), max(m), float(np.median(m))
    N = {}
    # A = smallest size, D = largest size, B and C = the sizes in between (when measured)
    letters = {scales[0]: "A", scales[-1]: "D"}
    for k, tag in zip(scales[1:-1], "BC"):
        letters[k] = tag

    def rows_txt(k):
        n = 1470 * k
        return "%.2f million" % (n / 1e6) if n >= 1e6 else "{:,}".format(n).replace(",", "\\,")
    for k in scales:
        for e, tag in (("SQL", "Sql"), ("SQL-CS", "Cs"), ("MDX", "Mdx")):
            a, b, m = rng_med(k, e)
            N["nOlap%s%sLo" % (tag, letters[k])], N["nOlap%s%sHi" % (tag, letters[k])] = num(a), num(b)
            N["nOlap%s%sMed" % (tag, letters[k])] = num(m)
            a, b, m = rng_med(k, e, "froid")
            N["nOlapCold%s%sMed" % (tag, letters[k])] = num(m)
    for eng, tag in (("SQL", "Sql"), ("SQL-CS", "Cs")):
        for k in scales:
            r = [t["ratio"] for t in T if t["scale"] == k and t["engine"] == eng]
            N["nOlapRatio%s%sLo" % (tag, letters[k])] = "%.1f" % min(r) if min(r) < 10 else "%.0f" % min(r)
            N["nOlapRatio%s%sHi" % (tag, letters[k])] = "%.1f" % max(r) if max(r) < 10 else "%.0f" % max(r)
            N["nOlapRatio%s%sMed" % (tag, letters[k])] = ("%.1f" if np.median(r) < 10 else "%.0f") % np.median(r)
    sig = [t for t in T if t["p_holm"] < 0.05]
    N["nOlapTests"], N["nOlapTestsSig"] = str(len(T)), str(len(sig))
    N["nOlapMdxWins"] = str(sum(1 for t in T if t["p_holm"] < 0.05 and t["ratio"] > 1))
    N["nOlapSqlWins"] = str(sum(1 for t in T if t["p_holm"] < 0.05 and t["ratio"] < 1))
    N["nOlapOps"], N["nOlapScales"] = str(len(ops)), str(len(scales))
    reps = {k: len(d[(k, ops[0]["op"], "MDX", "chaud")]) for k in scales}
    cold = {k: len(d[(k, ops[0]["op"], "MDX", "froid")]) for k in scales}
    N["nOlapWarm"], N["nOlapWarmBig"], N["nOlapCold"] = str(reps[scales[0]]), str(reps[scales[-1]]), str(cold[scales[0]])
    N["nOlapRowsMax"], N["nOlapRepMax"] = rows_txt(scales[-1]), "{:,}".format(scales[-1]).replace(",", "\\,")
    N["nOlapWarmNote"] = "" if reps[scales[-1]] == reps[scales[0]] else " (%d at %s rows)" % (reps[scales[-1]], rows_txt(scales[-1]))
    gain = [S[(scales[-1], o["op"], "SQL", "chaud")][0] / S[(scales[-1], o["op"], "SQL-CS", "chaud")][0] for o in ops]
    N["nOlapCsGain"] = "%.1f" % float(np.median(gain))
    N["nOlapSqlWinSizes"] = ", ".join(sorted({rows_txt(t["scale"]) for t in T if t["p_holm"] < 0.05 and t["ratio"] < 1},
                                             key=lambda x: (len(x), x))) or "none"
    N["nOlapRuns"] = "{:,}".format(sum(len(v) for v in d.values())).replace(",", "\\,")
    N["nOlapChecks"] = str(len(ver))
    N["nOlapLenSql"] = "%.0f" % np.median([q[0] for q in Q.values()])
    N["nOlapLenMdx"] = "%.0f" % np.median([q[1] for q in Q.values()])
    N["nOlapJoinsMax"] = str(max(q[2] for q in Q.values()))
    open(os.path.join(GEN, "olap_nums.tex"), "w", encoding="utf-8", newline="\n").write(
        "".join("\\newcommand{\\%s}{%s}\n" % kv for kv in sorted(N.items())))
    for kv in sorted(N.items()):
        print(*kv)


if __name__ == "__main__":
    main()
