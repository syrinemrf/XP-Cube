# -*- coding: utf-8 -*-
"""Prépare les fichiers CSV du tableau de bord AttriCube (MLOps + XP-Cube).

Usage : python preparer_donnees.py [chemin du dépôt MLOps]
Lit, sans rien modifier : le dépôt MLOps (data/processed, reports) et C:\\XP-Cube\\data.
Écrit dans ../data. Appelle une fois l'API déployée pour garder un instantané de secours.
"""
import json
import sys
import urllib.request
from pathlib import Path

import pandas as pd

ICI = Path(__file__).resolve().parent
OUT = ICI.parent / "data"
XP = ICI.parent.parent / "data"
MLOPS = Path(sys.argv[1] if len(sys.argv) > 1 else "//wsl.localhost/Ubuntu-22.04/home/syrine/mlops-cours-2026")
API = "https://scoring-api-652468440725.europe-west1.run.app"
OUT.mkdir(exist_ok=True)


def band(s, edges, labels):
    return pd.cut(s, edges, labels=labels, right=False).astype(str)


# ---- employés : les 27 variables attendues par l'API + attributs d'analyse
tr = pd.read_csv(MLOPS / "data/processed/train.csv").assign(MLOpsSet="Train")
te = pd.read_csv(MLOPS / "data/processed/test.csv").assign(MLOpsSet="Test")
emp = pd.concat([tr, te]).sort_values("EmployeeNumber").reset_index(drop=True)
assert len(emp) == 1470 and emp.EmployeeNumber.is_unique and not emp.isna().any().any()
FEATURES = [c for c in tr.columns if c not in ("EmployeeNumber", "Age", "Gender", "MaritalStatus", "Attrition", "MLOpsSet")]
assert len(FEATURES) == 27
emp["Left"] = (emp.Attrition == "Yes").astype(int)
emp["AgeBand"] = band(emp.Age, [0, 30, 40, 50, 200], ["1: under 30", "2: 30-39", "3: 40-49", "4: 50 and over"])
emp["TenureBand"] = band(emp.YearsAtCompany, [0, 2, 5, 10, 200], ["1: under 2 years", "2: 2-4 years", "3: 5-9 years", "4: 10 years and over"])
emp["IncomeBand"] = band(emp.MonthlyIncome, [0, 3000, 6000, 10000, 10**9], ["1: under 3,000", "2: 3,000-5,999", "3: 6,000-9,999", "4: 10,000 and over"])
emp.to_csv(OUT / "employees.csv", index=False)

# ---- scores de l'étude XP-Cube : une ligne par (employé, politique), avec le pli de test
POL = {1: "LR-lin (raw)", 2: "LR-lin + Platt", 3: "LR-lin + isotonic", 4: "LR-lin + CMC", 5: "LR-lin + MCB",
       6: "LR-cat (retrained)", 7: "GBM", 8: "B1: department rate"}
FAM = {1: "No recalibration", 2: "Global recalibration", 3: "Global recalibration", 4: "Cube-aware recalibration",
       5: "Cube-aware recalibration", 6: "Other models", 7: "Other models", 8: "Other models"}
sc = pd.read_csv(XP / "scores_etude2.csv")
assert len(sc) == 8 * 1470
sc = sc.merge(emp[["EmployeeNumber", "Left"]], on="EmployeeNumber", validate="m:1")
sc["Policy"] = sc.PolitiqueKey.map(POL)
sc["PolicyOrder"] = sc.PolitiqueKey
sc["PolicyFamily"] = sc.PolitiqueKey.map(FAM)
sc["Fold"] = "Fold " + (sc.Pli + 1).astype(str)
sc["Variance"] = sc.Prob * (1 - sc.Prob)
sc[["EmployeeNumber", "Policy", "PolicyOrder", "PolicyFamily", "Fold", "Left", "Prob", "Variance"]].to_csv(OUT / "cube_scores.csv", index=False)

# ---- instantané de l'API (secours si l'API ne répond pas pendant une actualisation)
inst = json.loads(emp[FEATURES].to_json(orient="records"))
preds = []
for i in range(0, len(inst), 500):
    req = urllib.request.Request(API + "/predict", json.dumps({"instances": inst[i:i + 500]}).encode(), {"Content-Type": "application/json"})
    preds += json.load(urllib.request.urlopen(req, timeout=120))["predictions"]
meta = json.load(urllib.request.urlopen(API + "/metadata", timeout=60))
snap = pd.DataFrame({"EmployeeNumber": emp.EmployeeNumber, "Probability": [p["probability"] for p in preds], "Flag": [p["prediction"] for p in preds]})
snap.to_csv(OUT / "api_snapshot.csv", index=False)
pd.DataFrame([{"ApiVersion": meta["api_version"], "ModelVersion": meta["model"]["model_version"], "ModelAlias": meta["model"]["model_alias"],
               "Threshold": meta["threshold"], "ExportedAt": meta["model"]["exported_at"]}]).to_csv(OUT / "api_snapshot_info.csv", index=False)

# ---- faits du projet MLOps (rapports du dépôt)
m9 = json.load(open(MLOPS / "reports/metrics-served.json"))
pair = json.load(open(MLOPS / "reports/ab/comparaison-appariee.json"))
ab = json.load(open(MLOPS / "reports/ab/resultat.json"))
b = pair["models"]["B"]
rows = [("v9 (served)", "ROC AUC", m9["roc_auc"]), ("v9 (served)", "Brier score", m9["brier_score"]), ("v9 (served)", "Precision", m9["precision"]),
        ("v9 (served)", "Recall", m9["recall"]), ("v9 (served)", "Missed leavers", m9["fn"]), ("v9 (served)", "False alarms", m9["fp"]),
        ("v9 (served)", "Business cost", m9["business_cost"]),
        ("v7 (previous)", "Missed leavers", b["fn"]), ("v7 (previous)", "False alarms", b["fp"]), ("v7 (previous)", "Business cost", b["cost"])]
pd.DataFrame(rows, columns=["Model", "Metric", "Value"]).to_csv(OUT / "mlops_model_metrics.csv", index=False)
pd.DataFrame([
    ("Randomized A/B test", "147 + 147 employees", ab["diff"], ab["ci"][0], ab["ci"][1], 1),
    ("Paired replay", "294 employees, both models", pair["diff"], pair["ci"][0], pair["ci"][1], 2),
], columns=["Design", "Sample", "CostDifference", "CiLow", "CiHigh", "Order"]).to_csv(OUT / "mlops_ab_test.csv", index=False)
pd.DataFrame([("A: v9 (served)", ab["n"]["A"], ab["cost"]["A"]), ("B: v7 (previous)", ab["n"]["B"], ab["cost"]["B"])],
             columns=["Arm", "Employees", "MeanCost"]).to_csv(OUT / "mlops_ab_arms.csv", index=False)
dr = json.load(open(MLOPS / "reports/drift.json"))
drift = pd.DataFrame([{"Feature": c["column"], "PSI": c["psi"], "Drifted": "Yes" if c["drift"] else "No"} for c in dr["columns"] if c.get("psi") is not None])
drift.sort_values("PSI", ascending=False).head(12).to_csv(OUT / "mlops_drift.csv", index=False)      # les 12 variables les plus décalées
sh = json.load(open(MLOPS / "reports/shap_importance.json"))["importance"]
pd.DataFrame(sorted(sh.items(), key=lambda kv: -kv[1])[:10], columns=["Feature", "Importance"]).to_csv(OUT / "mlops_shap.csv", index=False)

for f in sorted(OUT.glob("*.csv")):
    print(f"{f.name:28s} {sum(1 for _ in open(f, encoding='utf-8')) - 1:6d} lignes")
print("somme des probabilités API :", round(snap.Probability.sum(), 2), "| départs observés :", int(emp.Left.sum()), "| signalés :", int(snap.Flag.sum()))
