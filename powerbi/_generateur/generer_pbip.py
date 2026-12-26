# -*- coding: utf-8 -*-
"""Génère le projet Power BI « AttriCube » (PBIP : modèle TMDL + rapport PBIR).

Usage : python generer_pbip.py      (écrit ../AttriCube.pbip et ses deux dossiers ; les réécrit à chaque lancement)

Le tableau de bord réunit deux projets :
  - MLOps : le modèle d'attrition servi par l'API déployée (Cloud Run). À chaque actualisation, Power BI
    envoie les 1 470 profils à POST /predict et lit GET /metadata. Si l'API ne répond pas, un instantané prend le relais.
  - XP-Cube : les quatre mesures additives N, O, E, V et l'audit de calibration par cellule.
Toutes les sources sont des URL publiques (fichiers du dépôt GitHub et API) : aucune passerelle n'est nécessaire.
"""
import json
import shutil
from pathlib import Path

import pbir_base as B
from pbir_base import (ALERTE, BLUE, FOND, GRILLE, GRIS_DOUX, NAVY, NEUTRE, SCHEMA, TEAL, TEXTE, VIOLET, Page, champ, conteneur,
                       couleur, couleur_mesure, ecrire, format_cellule, ident, lit, q, qref, tag)

ICI = Path(__file__).resolve().parent
SORTIE = ICI.parent
NOM = "AttriCube"
RAPPORT, MODELE = SORTIE / f"{NOM}.Report", SORTIE / f"{NOM}.SemanticModel"
DATA = "https://raw.githubusercontent.com/syrinemrf/XP-Cube/main/powerbi/data/"
API = "https://scoring-api-652468440725.europe-west1.run.app"

FEATURES_NUM = ["DailyRate", "DistanceFromHome", "HourlyRate", "MonthlyIncome", "MonthlyRate", "NumCompaniesWorked", "PercentSalaryHike",
                "TotalWorkingYears", "TrainingTimesLastYear", "YearsAtCompany", "YearsInCurrentRole", "YearsSinceLastPromotion", "YearsWithCurrManager"]
FEATURES_CAT = ["BusinessTravel", "Department", "EducationField", "JobRole", "OverTime", "Education", "EnvironmentSatisfaction", "JobInvolvement",
                "JobLevel", "JobSatisfaction", "PerformanceRating", "RelationshipSatisfaction", "StockOptionLevel", "WorkLifeBalance"]

# ------------------------------------------------------------------------------------------------ modèle
TYPES = {"int": ("Int64.Type", "int64", "0"), "num": ("type number", "double", "#,0.00"), "txt": ("type text", "string", None),
         "dt": ("type datetime", "dateTime", "dd mmm yyyy hh:nn")}


def csv_m(fichier, cols):
    """Requête M : lecture d'un CSV public du dépôt, typé avec la culture en-US."""
    types = ", ".join(f'{{"{c}", {TYPES[t][0]}}}' for c, t in cols)
    return ([f'Source = Csv.Document(Web.Contents("{DATA}{fichier}"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])',
             "Entetes = Table.PromoteHeaders(Source, [PromoteAllScalars = true])",
             "Colonnes = Table.SelectColumns(Entetes, {" + ", ".join(f'"{c}"' for c, _ in cols) + "})",
             f'Types = Table.TransformColumnTypes(Colonnes, {{{types}}}, "en-US")'], "Types")


def m_text(etapes, fin):
    return "\t\t\t\tlet\n" + ",\n".join("\t\t\t\t    " + e for e in etapes) + f"\n\t\t\t\tin\n\t\t\t\t    {fin}"


EMP_COLS = [("EmployeeNumber", "int"), ("Department", "txt"), ("JobRole", "txt"), ("JobLevel", "txt"), ("OverTime", "txt"), ("BusinessTravel", "txt"),
            ("Gender", "txt"), ("AgeBand", "txt"), ("TenureBand", "txt"), ("IncomeBand", "txt"), ("MonthlyIncome", "num"), ("YearsAtCompany", "num"),
            ("Attrition", "txt"), ("Left", "int"), ("MLOpsSet", "txt")]

# Scores en direct : l'API reçoit les 27 variables par paquets de 500 (limite de l'API : 1 000 profils par appel).
LIVE_M = [
    f'Source = Csv.Document(Web.Contents("{DATA}employees.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])',
    "Entetes = Table.PromoteHeaders(Source, [PromoteAllScalars = true])",
    'Types = Table.TransformColumnTypes(Entetes, {{"EmployeeNumber", Int64.Type}, ' + ", ".join(f'{{"{c}", type number}}' for c in FEATURES_NUM) + '}, "en-US")',
    "Variables = Table.SelectColumns(Types, {" + ", ".join(f'"{c}"' for c in FEATURES_NUM + FEATURES_CAT) + "})",
    "Identifiants = Types[EmployeeNumber]",
    "Paquets = List.Split(Table.ToRecords(Variables), 500)",
    f'Appel = (paquet as list) as list => Json.Document(Web.Contents("{API}/predict", [Headers = [#"Content-Type" = "application/json"], '
    'Content = Json.FromValue([instances = paquet]), Timeout = #duration(0, 0, 3, 0)]))[predictions]',
    "Predictions = List.Combine(List.Transform(Paquets, Appel))",
    'Direct = Table.FromColumns({Identifiants, List.Transform(Predictions, each [probability]), List.Transform(Predictions, each [prediction])}, '
    '{"EmployeeNumber", "Probability", "Flag"})',
    'DirectSource = Table.AddColumn(Direct, "Source", each "Live API", type text)',
    f'Secours0 = Table.PromoteHeaders(Csv.Document(Web.Contents("{DATA}api_snapshot.csv"), [Delimiter = ",", Encoding = 65001]), [PromoteAllScalars = true])',
    'Secours = Table.AddColumn(Secours0, "Source", each "Stored snapshot", type text)',
    "Choix = try Table.Buffer(DirectSource) otherwise Secours",
    'Typee = Table.TransformColumnTypes(Choix, {{"EmployeeNumber", Int64.Type}, {"Probability", type number}, {"Flag", Int64.Type}}, "en-US")',
    'Bande = Table.AddColumn(Typee, "RiskBand", each if [Probability] >= 0.5 then "3: High (50% and over)" else if [Probability] >= 0.2 '
    'then "2: Medium (20% to 49%)" else "1: Low (under 20%)", type text)',
]
INFO_M = [
    f'Appel = () => Json.Document(Web.Contents("{API}/metadata", [Timeout = #duration(0, 0, 1, 0)]))',
    'Direct = let m = Appel() in #table({"ApiVersion", "ModelVersion", "ModelAlias", "Threshold", "ExportedAt", "Source"}, '
    '{{m[api_version], m[model][model_version], m[model][model_alias], m[threshold], m[model][exported_at], "Live API"}})',
    f'Secours0 = Table.PromoteHeaders(Csv.Document(Web.Contents("{DATA}api_snapshot_info.csv"), [Delimiter = ",", Encoding = 65001]), [PromoteAllScalars = true])',
    'Secours = Table.AddColumn(Secours0, "Source", each "Stored snapshot", type text)',
    "Choix = try Table.Buffer(Direct) otherwise Secours",
    'Heure = Table.AddColumn(Choix, "RefreshedAt", each DateTimeZone.RemoveZone(DateTimeZone.UtcNow()), type datetime)',
    'Types = Table.TransformColumnTypes(Heure, {{"ApiVersion", type text}, {"ModelVersion", type text}, {"ModelAlias", type text}, '
    '{"Threshold", type number}, {"ExportedAt", type text}}, "en-US")',
]
POLICIES = ["LR-lin (raw)", "LR-lin + Platt", "LR-lin + isotonic", "LR-lin + CMC", "LR-lin + MCB", "LR-cat (retrained)", "GBM", "B1: department rate"]
POL_M = ['Source = #table(type table [Policy = text, PolicyOrder = Int64.Type], {' + ", ".join(f'{{"{p}", {i + 1}}}' for i, p in enumerate(POLICIES)) + "})"]

TABLES = {   # nom -> (colonnes, (étapes M, dernière étape), options de colonnes)
    "Employees": (EMP_COLS, csv_m("employees.csv", EMP_COLS), {"EmployeeNumber": {"isKey": True}}),
    "LiveScores": ([("EmployeeNumber", "int"), ("Probability", "num"), ("Flag", "int"), ("Source", "txt"), ("RiskBand", "txt")], (LIVE_M, "Bande"),
                   {"Probability": {"fmt": "0.0%"}}),
    "ApiInfo": ([("ApiVersion", "txt"), ("ModelVersion", "txt"), ("ModelAlias", "txt"), ("Threshold", "num"), ("ExportedAt", "txt"), ("Source", "txt"),
                 ("RefreshedAt", "dt")], (INFO_M, "Types"), {}),
    "Policies": ([("Policy", "txt"), ("PolicyOrder", "int")], (POL_M, "Source"), {"Policy": {"sortBy": "PolicyOrder"}, "PolicyOrder": {"hidden": True}}),
}
for _nom, _fichier, _cols, _opts in [
    ("CubeScores", "cube_scores.csv", [("EmployeeNumber", "int"), ("Policy", "txt"), ("PolicyOrder", "int"), ("PolicyFamily", "txt"), ("Fold", "txt"),
                                       ("Left", "int"), ("Prob", "num"), ("Variance", "num")], {"Policy": {"sortBy": "PolicyOrder"}, "PolicyOrder": {"hidden": True}}),
    ("ModelMetrics", "mlops_model_metrics.csv", [("Model", "txt"), ("Metric", "txt"), ("Value", "num")], {}),
    ("AbTest", "mlops_ab_test.csv", [("Design", "txt"), ("Sample", "txt"), ("CostDifference", "num"), ("CiLow", "num"), ("CiHigh", "num"), ("Order", "int")],
     {"Design": {"sortBy": "Order"}, "Order": {"hidden": True}}),
    ("AbArms", "mlops_ab_arms.csv", [("Arm", "txt"), ("Employees", "int"), ("MeanCost", "num")], {}),
    ("Drift", "mlops_drift.csv", [("Feature", "txt"), ("PSI", "num"), ("Drifted", "txt")], {}),
    ("Shap", "mlops_shap.csv", [("Feature", "txt"), ("Importance", "num")], {}),
]:
    TABLES[_nom] = (_cols, csv_m(_fichier, _cols), _opts)

RELATIONS = [("LiveScores", "EmployeeNumber", "Employees", "EmployeeNumber"), ("CubeScores", "EmployeeNumber", "Employees", "EmployeeNumber")]


def tmdl_table(nom):
    cols, (etapes, fin), opts = TABLES[nom]
    L = [f"table {q(nom)}", f"\tlineageTag: {tag('table', nom)}", ""]
    for c, ty in cols:
        _m, dt, fmt = TYPES[ty]
        o = opts.get(c, {})
        L += [f"\tcolumn {q(c)}", f"\t\tdataType: {dt}"]
        if o.get("isKey"):
            L.append("\t\tisKey")
        if o.get("fmt", fmt):
            L.append(f"\t\tformatString: {o.get('fmt', fmt)}")
        if o.get("hidden"):
            L.append("\t\tisHidden")
        L += [f"\t\tlineageTag: {tag('col', nom, c)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {c}"]
        if o.get("sortBy"):
            L.append(f"\t\tsortByColumn: {q(o['sortBy'])}")
        L += ["", "\t\tannotation SummarizationSetBy = Automatic", ""]
    L += [f"\tpartition {q(nom)} = m", "\t\tmode: import", "\t\tsource =", m_text(etapes, fin), "", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(L)


OK_C, BAD_C, MUTE_C = TEAL, ALERTE, "#AEB6C1"
MESURES = [
    # ---- effectif
    ("1. Workforce", "Employees", "COUNTROWS(Employees)", "#,0", "Number of employees in the current selection."),
    ("1. Workforce", "Observed leavers", "SUM(Employees[Left]) + 0", "#,0", "Employees who actually left (label of the data set)."),
    ("1. Workforce", "Attrition rate", "DIVIDE([Observed leavers], [Employees])", "0.0%", "Observed leavers divided by employees."),
    # ---- modèle servi par l'API (MLOps)
    ("2. Live model (API)", "Expected leavers (API)", "SUM(LiveScores[Probability])", "#,0.0",
     "Sum of the probabilities returned by the deployed API: the predictive measure E of the cube."),
    ("2. Live model (API)", "Average risk (API)", "AVERAGE(LiveScores[Probability])", "0.0%", "Mean probability returned by the API."),
    ("2. Live model (API)", "Scored employees", "COUNTROWS(LiveScores) + 0", "#,0", "Employees scored by the API in the current selection."),
    ("2. Live model (API)", "Flagged employees", "CALCULATE(COUNTROWS(LiveScores), LiveScores[Flag] = 1) + 0", "#,0",
     "Employees whose probability reaches the decision threshold of the API (0.5)."),
    ("2. Live model (API)", "Leavers caught", "SUMX(FILTER(LiveScores, LiveScores[Flag] = 1), RELATED(Employees[Left])) + 0", "#,0",
     "Observed leavers among the flagged employees."),
    ("2. Live model (API)", "Precision", "DIVIDE([Leavers caught], [Flagged employees])", "0%", "Share of flagged employees who left."),
    ("2. Live model (API)", "Recall", "DIVIDE([Leavers caught], [Observed leavers])", "0%", "Share of leavers who were flagged."),
    ("2. Live model (API)", "Gap (observed - expected)", "[Observed leavers] - [Expected leavers (API)]", "+#,0.0;-#,0.0;0.0",
     "Positive: the model predicts fewer departures than observed."),
    ("2. Live model (API)", "Observed / expected", "DIVIDE([Observed leavers], [Expected leavers (API)])", "0.00", "1.00 means calibrated in the cell."),
    ("2. Live model (API)", "Variance (API)", "SUMX(LiveScores, LiveScores[Probability] * (1 - LiveScores[Probability]))", "#,0.0",
     "Fourth additive measure V of XP-Cube, computed on the live scores."),
    ("2. Live model (API)", "z (API)", "DIVIDE([Gap (observed - expected)], SQRT([Variance (API)]))", "+0.00;-0.00;0.00",
     "Standardized discrepancy of the cell: (O - E) / sqrt(V)."),
    ("2. Live model (API)", "Cell status (API)",
     'VAR z = [z (API)]\nRETURN IF([Employees] < 30 || [Expected leavers (API)] < 5, "Too small", IF(ABS(z) > 1.96, "Outside band", "Within band"))',
     None, "Auditable cells have at least 30 employees and 5 expected leavers; the band is +/- 1.96."),
    ("2. Live model (API)", "Colour status (API)",
     f'SWITCH([Cell status (API)], "Outside band", "{BAD_C}", "Within band", "{OK_C}", "{MUTE_C}")', None, "Colour of the cell status."),
    ("2. Live model (API)", "Colour risk", f'VAR p = SELECTEDVALUE(LiveScores[Probability])\nRETURN IF(p >= 0.5, "{BAD_C}", IF(p >= 0.2, "{VIOLET}", "{TEAL}"))',
     None, "Colour of an employee's risk."),
    # ---- état de l'API
    ("3. API status", "Model served", '"v" & MAX(ApiInfo[ModelVersion])', None, "Version of the model returned by GET /metadata."),
    ("3. API status", "API version", "MAX(ApiInfo[ApiVersion])", None, "Version of the scoring API."),
    ("3. API status", "Score source", "MAX(ApiInfo[Source])", None, "Live API, or the stored snapshot when the API did not answer."),
    ("3. API status", "Status line",
     'VAR live = MAX(ApiInfo[Source]) = "Live API"\nRETURN IF(live, "Connected to the deployed API", "API unreachable: stored snapshot shown") & "   ·   model v" '
     '& MAX(ApiInfo[ModelVersion]) & " (" & MAX(ApiInfo[ModelAlias]) & ")   ·   API " & MAX(ApiInfo[ApiVersion]) & "   ·   scored on " '
     '& FORMAT(MAX(ApiInfo[RefreshedAt]), "dd mmm yyyy hh:nn") & " UTC"', None, "One-line status of the last refresh."),
    ("3. API status", "Colour status line", f'IF(MAX(ApiInfo[Source]) = "Live API", "{TEAL}", "{ALERTE}")', None, "Green when the scores come from the live API."),
    # ---- audit du cube (XP-Cube)
    ("4. Cube audit", "N", "COUNTROWS(CubeScores) + 0", "#,0", "Individuals of the cell (first additive measure)."),
    ("4. Cube audit", "O", "SUM(CubeScores[Left]) + 0", "#,0", "Observed departures (second additive measure)."),
    ("4. Cube audit", "E", "SUM(CubeScores[Prob])", "#,0.0", "Expected departures: sum of the probabilities (third additive measure)."),
    ("4. Cube audit", "V", "SUM(CubeScores[Variance])", "#,0.0", "Sum of p(1 - p) (fourth additive measure)."),
    ("4. Cube audit", "O - E", "[O] - [E]", "+#,0.0;-#,0.0;0.0", "Discrepancy of the cell."),
    ("4. Cube audit", "z", "DIVIDE([O] - [E], SQRT([V]))", "+0.00;-0.00;0.00", "Standardized discrepancy (O - E) / sqrt(V), exact at every level."),
    ("4. Cube audit", "Cell status", 'VAR z = [z]\nRETURN IF([N] < 30 || [E] < 5, "Too small", IF(ABS(z) > 1.96, "Outside band", "Within band"))', None,
     "Auditable cells have at least 30 individuals and 5 expected departures."),
    ("4. Cube audit", "Colour status", f'SWITCH([Cell status], "Outside band", "{BAD_C}", "Within band", "{OK_C}", "{MUTE_C}")', None, "Colour of the cell status."),
    ("4. Cube audit", "Dispersion (job roles)",
     "AVERAGEX(FILTER(VALUES(Employees[JobRole]), [N] >= 30 && [E] >= 5), [z] ^ 2)", "0.00", "Mean of z squared over the auditable job roles: about 1 when calibrated."),
    ("4. Cube audit", "Dispersion by policy",
     "CALCULATE([Dispersion (job roles)], REMOVEFILTERS(CubeScores[Policy], CubeScores[PolicyOrder], CubeScores[PolicyFamily]), "
     "TREATAS(VALUES(Policies[Policy]), CubeScores[Policy]))", "0.00", "Same dispersion for each recalibration policy, whatever the policy slicer."),
    # ---- MLOps
    ("5. MLOps", "ROC AUC (v9)", 'CALCULATE(MAX(ModelMetrics[Value]), ModelMetrics[Metric] = "ROC AUC")', "0.000", "Test ROC AUC of the served model."),
    ("5. MLOps", "Brier score (v9)", 'CALCULATE(MAX(ModelMetrics[Value]), ModelMetrics[Metric] = "Brier score")', "0.000", "Test Brier score of the served model."),
    ("5. MLOps", "Business cost (v9)", 'CALCULATE(MAX(ModelMetrics[Value]), ModelMetrics[Metric] = "Business cost", ModelMetrics[Model] = "v9 (served)")', "0",
     "Missed leavers + false alarms on the 294 test profiles."),
    ("5. MLOps", "Business cost (v7)", 'CALCULATE(MAX(ModelMetrics[Value]), ModelMetrics[Metric] = "Business cost", ModelMetrics[Model] = "v7 (previous)")', "0",
     "Same cost for the previous model."),
    ("5. MLOps", "Metric value", "SUM(ModelMetrics[Value])", "0", "Value of the selected metric."),
    ("5. MLOps", "Cost difference", "IF(HASONEVALUE(AbTest[Design]), SUM(AbTest[CostDifference]))", "+0.000;-0.000;0.000", "Mean cost per profile, v7 minus v9."),
    ("5. MLOps", "CI low", "IF(HASONEVALUE(AbTest[Design]), SUM(AbTest[CiLow]))", "+0.000;-0.000;0.000", "Lower bound of the 95% interval."),
    ("5. MLOps", "CI high", "IF(HASONEVALUE(AbTest[Design]), SUM(AbTest[CiHigh]))", "+0.000;-0.000;0.000", "Upper bound of the 95% interval."),
    ("5. MLOps", "Mean cost per profile", "SUM(AbArms[MeanCost])", "0.000", "Mean business cost per profile in each arm."),
    ("5. MLOps", "PSI", "SUM(Drift[PSI])", "0.000", "Population stability index of the feature (alert above 0.25)."),
    ("5. MLOps", "SHAP importance", "SUM(Shap[Importance])", "0.00", "Mean absolute SHAP value (log-odds)."),
    ("5. MLOps", "Features above PSI 0.25", "COUNTROWS(FILTER(Drift, Drift[PSI] > 0.25)) + 0", "0", "Number of features above the drift threshold."),
]
B.MESURES[:] = MESURES


def generer_modele():
    if MODELE.exists():
        shutil.rmtree(MODELE)
    d = MODELE / "definition"
    ecrire(MODELE / "definition.pbism", {"$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.0", "settings": {}})
    ecrire(MODELE / ".platform", {"$schema": f"{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json",
                                  "metadata": {"type": "SemanticModel", "displayName": NOM}, "config": {"version": "2.0", "logicalId": tag("logical", "modele")}})
    ecrire(d / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n\n")
    noms = list(TABLES) + ["Indicators"]
    ecrire(d / "model.tmdl", "\n".join([
        "model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tdiscourageImplicitMeasures", "\tsourceQueryCulture: en-US",
        "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "", "annotation __PBI_TimeIntelligenceEnabled = 0", "",
        "annotation PBI_QueryOrder = " + json.dumps(noms), ""] + [f"ref table {q(n)}" for n in noms] + [""]))
    rel = []
    for f, fc, t, tc in RELATIONS:
        rel += [f"relationship {tag('rel', f, fc, t)}", f"\tfromColumn: {q(f)}.{q(fc)}", f"\ttoColumn: {q(t)}.{q(tc)}", ""]
    ecrire(d / "relationships.tmdl", "\n".join(rel))
    for nom in TABLES:
        ecrire(d / "tables" / f"{nom}.tmdl", tmdl_table(nom))
    ecrire(d / "tables" / "Indicators.tmdl", B.tmdl_mesures())


# ------------------------------------------------------------------------------------------------ rapport
LOGO = "attricube_logo_white.png"


def axes():
    return {"categoryAxis": [{"properties": {"show": lit(True), "fontSize": lit(9), "fontColor": couleur(GRIS_DOUX), "showAxisTitle": lit(False)}}],
            "valueAxis": [{"properties": {"show": lit(True), "fontSize": lit(9), "fontColor": couleur(NEUTRE), "gridlineShow": lit(True),
                                          "gridlineColor": couleur(GRILLE), "showAxisTitle": lit(False)}}]}


def couleurs_series(*paires):
    """Couleur fixe par mesure (série) d'un graphique."""
    return [{"properties": {"fill": couleur(c)}, "selector": {"metadata": qref(m)}} for m, c in paires]


def couleur_par_mesure(m):
    """Couleur de chaque barre donnée par une mesure (mise en forme conditionnelle)."""
    return [{"properties": {"fill": {"solid": {"color": {"expr": champ(m)}}}}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]


def filtre_in(table, colonne, valeurs):
    return {"name": ident("filtre", table, colonne), "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": colonne}},
            "type": "Categorical", "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}], "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": colonne}}],
                "Values": [[{"Literal": {"Value": "'" + v + "'"}}] for v in valeurs]}}}]}}


NAV = [("overview", "Overview"), ("live", "Live scoring"), ("served", "Served model"), ("cube", "Cube audit"), ("mlops", "MLOps")]
SANS = {"background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}],
        "dropShadow": [{"properties": {"show": lit(False)}}], "title": [{"properties": {"show": lit(False)}}]}


class P(Page):
    def onglets(self):
        """Barre d'onglets : un cadre de texte par page (plein pour la page active) et, par-dessus, un bouton invisible qui porte le lien."""
        for i, (cle, lib) in enumerate(NAV):
            actif = cle == self.nom
            x = 16 + i * 251
            self.ajouter("nav_" + cle, x, 71, 244, 30, {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": [
                {"textRuns": [{"value": lib, "textStyle": {"fontSize": "10pt", "fontWeight": "bold", "color": "#FFFFFF" if actif else NAVY}}],
                 "horizontalTextAlignment": "center"}]}}]}},
                vco={"background": [{"properties": {"show": lit(True), "color": couleur(TEAL if actif else "#FFFFFF"), "transparency": lit(0)}}],
                     "border": [{"properties": {"show": lit(True), "color": couleur(TEAL if actif else "#C9D3E0"), "radius": lit(6)}}],
                     "dropShadow": [{"properties": {"show": lit(False)}}], "title": [{"properties": {"show": lit(False)}}]})
        for i, (cle, lib) in enumerate(NAV):
            if cle != self.nom:
                vco = dict(SANS)
                vco["visualLink"] = [{"properties": {"show": lit(True), "type": lit("PageNavigation"), "navigationSection": lit(ident("page", cle))}}]
                self.ajouter("go_" + cle, 16 + i * 251, 71, 244, 30, {"visualType": "actionButton", "objects": {
                    "icon": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}],
                    "fill": [{"properties": {"show": lit(False)}}], "text": [{"properties": {"show": lit(False)}}]}}, vco=vco)

    def __init__(self, nom, titre, sous_titre):
        self.nom, self.id, self.titre, self.visuels = nom, ident("page", nom), titre, []
        self.texte(titre, 224, 4, 700, 34, taille=12, gras=True, couleur_t="#FFFFFF")      # titre mobile (sous le bandeau en version bureau)
        self.visuels[-1]["name"] = ident(nom, "m_title")
        self.forme("hdr", 0, 0, 1280, 64, NAVY)
        self.forme("hdr_line", 0, 64, 1280, 3, TEAL)
        self.ajouter("logo", 16, 8, 176, 48, {"visualType": "image", "objects": {
            "general": [{"properties": {"imageUrl": {"expr": {"ResourcePackageItem": {
                "PackageName": "RegisteredResources", "PackageType": 1, "ItemName": LOGO}}}}}],
            "imageScaling": [{"properties": {"imageScalingType": lit("Fit")}}]}},
            vco={"background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}],
                 "dropShadow": [{"properties": {"show": lit(False)}}], "title": [{"properties": {"show": lit(False)}}]})
        self.texte(titre, 224, 0, 780, 40, taille=17, gras=True, couleur_t="#FFFFFF")
        self.texte(sous_titre, 224, 35, 800, 28, taille=10, couleur_t="#C9D6EA")
        self.texte("MLOps  ×  XP-Cube", 1040, 15, 224, 34, taille=11, gras=True, couleur_t="#A9DDD3")
        self.onglets()

    def kpi(self, cle, mesure, titre, x, y, w=236, h=92, col=NAVY, taille=26, **kw):
        return self.carte(cle, mesure, titre, x, y, w, h, taille=taille, couleur_v=col, **kw)

    def etat(self, y=105):
        self.carte("etat", "[Status line]", None, 16, y, 1248, 36, taille=10, couleur_v="#FFFFFF", couleur_fond_mesure="[Colour status line]", retour=True)

    def note(self, cle, x, y, w, h, titre, lignes):
        self.ajouter(cle, x, y, w, h, {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": [
            {"textRuns": [{"value": l, "textStyle": {"fontSize": "10pt", "color": TEXTE}}]} for l in lignes]}}]}}, vco=conteneur(titre))

    def barres(self, cle, type_v, x, y, w, h, titre, categorie, valeurs, sous_titre=None, tri=None, noms=None, serie=None, points=None, legende=None,
               etiquettes=True):
        obj = axes()
        if type_v == "clusteredBarChart":
            obj["categoryAxis"][0]["properties"]["maxMarginFactor"] = lit(50)
        montrer = (len(valeurs) > 1 or bool(serie)) if legende is None else legende
        obj["legend"] = [{"properties": {"show": lit(montrer), "position": lit("Top"), "fontSize": lit(9), "labelColor": couleur(GRIS_DOUX)}}]
        obj["labels"] = [{"properties": {"show": lit(etiquettes), "fontSize": lit(9), "color": couleur("#3A4658"), "labelDisplayUnits": lit(1), "labelPosition": lit("OutsideEnd")}}]
        if points:
            obj["dataPoint"] = points
        return self.graphique(cle, type_v, x, y, w, h, titre, categorie, valeurs, serie=serie, tri=tri, sous_titre=sous_titre, objets=obj, noms=noms)


MOBILE = f"{SCHEMA}/item/report/definition/visualContainerMobileState/2.7.0/schema.json"
M_W, M_MARGE, M_GAP = 320, 8, 8


def mobile(p, lignes):
    """Place les visuels de la page sur le canevas mobile. lignes : liste de lignes ; une ligne = [(clé, hauteur, titre court)] à 1 ou 2 visuels."""
    par_nom = {v["name"]: v for v in p.visuels}

    def poser(cle, x, y, w, h, z, titre=None, taille=None, sous=None):
        v = par_nom[ident(p.nom, cle)]
        m = {"$schema": MOBILE, "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}}
        vco = {}
        if titre:
            vco["title"] = [{"properties": {"show": lit(True), "text": lit(titre), "fontSize": lit(10)}}]
        if "subTitle" in v["visual"].get("visualContainerObjects", {}):
            vco["subTitle"] = [{"properties": {"show": lit(True), "text": lit(sous), "fontSize": lit(9)}}] if sous else [{"properties": {"show": lit(False)}}]
        if vco:
            m["visualContainerObjects"] = vco
        if taille:
            m["objects"] = {"labels": [{"properties": {"fontSize": lit(taille)}}]}
        v["_mobile"] = m

    poser("hdr", 0, 0, M_W, 84, 0)
    poser("logo", 8, 6, 140, 38, 1000)
    poser("m_title", 8, 46, 304, 32, 2000)
    for i, (cle, lib) in enumerate(NAV):
        r, c = divmod(i, 2)
        w = 304 if i == len(NAV) - 1 else 148
        poser("nav_" + cle, 8 + c * 156, 92 + r * 36, w, 30, 2100 + i * 10)
        if cle != p.nom:
            poser("go_" + cle, 8 + c * 156, 92 + r * 36, w, 30, 2500 + i * 10)
    y, z = 204, 3000
    for ligne in lignes:
        n = len(ligne)
        w = (M_W - 2 * M_MARGE - (n - 1) * M_GAP) // n
        for i, item in enumerate(ligne):
            cle, h, titre = item[0], item[1], item[2] if len(item) > 2 else None
            taille = item[3] if len(item) > 3 else None
            sous = item[4] if len(item) > 4 else None
            poser(cle, M_MARGE + i * (w + M_GAP), y, w, h, z, titre, taille, sous)
            z += 1000
        y += max(i[1] for i in ligne) + M_GAP


def page_overview():
    p = P("overview", "Overview", "One model, served by an API and audited cell by cell in a cube · 1,470 employees (IBM HR sample)")
    p.etat()
    y = 148
    p.kpi("k_emp", "[Employees]", "Employees", 16, y, h=88)
    p.kpi("k_obs", "[Observed leavers]", "Observed leavers", 268, y, h=88)
    p.kpi("k_exp", "[Expected leavers (API)]", "Expected leavers (live API)", 520, y, h=88, col=BLUE)
    p.kpi("k_flag", "[Flagged employees]", "Flagged at risk (≥ 50%)", 772, y, h=88, col=VIOLET)
    p.kpi("k_z", "[z (API)]", "Calibration gap z", 1024, y, w=240, h=88, couleur_texte_mesure="[Colour status (API)]")
    deux = couleurs_series(("[Observed leavers]", NAVY), ("[Expected leavers (API)]", TEAL))
    p.barres("dept", "clusteredColumnChart", 16, 248, 400, 460, "Observed and expected leavers by department", "Employees.Department",
             ["[Observed leavers]", "[Expected leavers (API)]"], sous_titre="Expected = sum of the probabilities returned by the API",
             noms={"[Observed leavers]": "Observed", "[Expected leavers (API)]": "Expected (API)", "Employees.Department": "Department"}, points=deux)
    p.barres("role", "clusteredBarChart", 428, 248, 500, 460, "Observed and expected leavers by job role", "Employees.JobRole",
             ["[Observed leavers]", "[Expected leavers (API)]"], sous_titre="Where the two bars differ, the model is off",
             tri=("[Observed leavers]", "Descending"),
             noms={"[Observed leavers]": "Observed", "[Expected leavers (API)]": "Expected (API)", "Employees.JobRole": "Job role"}, points=deux)
    p.barres("bands", "clusteredColumnChart", 940, 248, 324, 236, "Employees by risk level", "LiveScores.RiskBand", ["[Scored employees]"],
             sous_titre="Probability returned by the API", noms={"LiveScores.RiskBand": "Risk", "[Scored employees]": "Employees"},
             points=couleurs_series(("[Scored employees]", BLUE)), legende=False)
    p.note("how", 940, 496, 324, 212, "How to read this dashboard", [
        "1. MLOps: a logistic regression (v9) is trained, tested and served by a public API.",
        "2. On every refresh, Power BI sends the 1,470 profiles to the API and stores the probabilities.",
        "3. XP-Cube: the sum of the probabilities becomes a cube measure, compared with the observed departures in every cell."])
    mobile(p, [[("etat", 76)], [("k_emp", 70, "Employees", 22), ("k_obs", 70, "Observed leavers", 22)],
               [("k_exp", 70, "Expected (live API)", 22), ("k_flag", 70, "Flagged at risk", 22)], [("k_z", 70, "Calibration gap z", 22)],
               [("dept", 260, "Observed vs expected by department")], [("role", 360, "Observed vs expected by job role")],
               [("bands", 230)], [("how", 250)]])
    return p


def page_live():
    p = P("live", "Live scoring", "Probabilities returned by the deployed API (POST /predict) for the current selection")
    p.etat()
    y = 148
    p.segment("s_dept", "Employees.Department", "Department", 16, y, 196, 74)
    p.segment("s_role", "Employees.JobRole", "Job role", 220, y, 196, 74)
    p.segment("s_ot", "Employees.OverTime", "Overtime", 424, y, 150, 74)
    p.kpi("k_avg", "[Average risk (API)]", "Average risk", 586, y, 128, 74, taille=18, col=BLUE)
    p.kpi("k_flag", "[Flagged employees]", "Flagged", 722, y, 128, 74, taille=18, col=VIOLET)
    p.kpi("k_caught", "[Leavers caught]", "Leavers caught", 858, y, 128, 74, taille=18)
    p.kpi("k_prec", "[Precision]", "Precision", 994, y, 128, 74, taille=18)
    p.kpi("k_rec", "[Recall]", "Recall", 1130, y, 134, 74, taille=18)
    p.tableau("top", 16, 234, 452, 474, "Employees ranked by risk",
              ["Employees.EmployeeNumber", "Employees.JobRole", "Employees.OverTime", "LiveScores.Probability", "Employees.Attrition"],
              noms={"Employees.EmployeeNumber": "Employee", "Employees.JobRole": "Job role", "Employees.OverTime": "Overtime",
                    "LiveScores.Probability": "Risk (API)", "Employees.Attrition": "Left"},
              tri=("LiveScores.Probability", "Descending"),
              formats=[{"properties": {"fontColor": couleur_mesure("[Colour risk]")}, "selector": {"metadata": "LiveScores.Probability"}}],
              sous_titre="Fictitious employees (IBM sample): never use for a real HR decision")
    p.barres("avg_role", "clusteredBarChart", 480, 234, 386, 474, "Average risk by job role", "Employees.JobRole", ["[Average risk (API)]"],
             tri=("[Average risk (API)]", "Descending"), sous_titre="Mean probability returned by the API",
             noms={"Employees.JobRole": "Job role", "[Average risk (API)]": "Average risk"},
             points=couleurs_series(("[Average risk (API)]", BLUE)), legende=False)
    p.barres("shap", "clusteredBarChart", 878, 234, 386, 474, "Top 10 drivers of the model (SHAP)", "Shap.Feature", ["[SHAP importance]"],
             tri=("[SHAP importance]", "Descending"), sous_titre="Mean absolute SHAP value (log-odds)",
             noms={"Shap.Feature": "Feature", "[SHAP importance]": "Importance"}, points=couleurs_series(("[SHAP importance]", TEAL)), legende=False)
    mobile(p, [[("etat", 76)], [("s_dept", 74)], [("s_role", 74)], [("s_ot", 74)],
               [("k_avg", 66, "Average risk", 20), ("k_flag", 66, "Flagged", 20)], [("k_caught", 66, "Leavers caught", 20), ("k_prec", 66, "Precision", 20)],
               [("k_rec", 66, "Recall", 20)], [("avg_role", 340)], [("top", 420)], [("shap", 360)]])
    return p


def page_served():
    p = P("served", "The served model inside the cube", "Do the summed probabilities of the API add up? Observed against expected in every cell")
    p.etat()
    y = 148
    p.kpi("k_o", "[Observed leavers]", "O · observed", 16, y, 196, 84)
    p.kpi("k_e", "[Expected leavers (API)]", "E · expected (API)", 220, y, 196, 84, col=BLUE)
    p.kpi("k_gap", "[Gap (observed - expected)]", "O − E", 424, y, 196, 84)
    p.kpi("k_ratio", "[Observed / expected]", "O / E (1.00 = calibrated)", 628, y, 196, 84)
    p.kpi("k_z", "[z (API)]", "z = (O − E) / √V", 832, y, 196, 84, couleur_texte_mesure="[Colour status (API)]")
    p.segment("s_set", "Employees.MLOpsSet", "Data set of the model", 1036, y, 228, 84)
    cols = ["[Employees]", "[Observed leavers]", "[Expected leavers (API)]", "[Gap (observed - expected)]", "[z (API)]", "[Cell status (API)]"]
    noms = {"[Employees]": "N", "[Observed leavers]": "O", "[Expected leavers (API)]": "E", "[Gap (observed - expected)]": "O − E", "[z (API)]": "z",
            "[Cell status (API)]": "Status", "Employees.Department": "Department", "Employees.JobRole": "Job role", "Employees.OverTime": "Overtime",
            "Employees.JobLevel": "Job level"}
    p.tableau("mat", 16, 244, 640, 362, "Audit by job role", ["Employees.JobRole"] + cols, noms=noms, tri=("[z (API)]", "Descending"),
              formats=[{"properties": {"fontColor": couleur_mesure("[Colour status (API)]")}, "selector": {"metadata": qref("[z (API)]")}},
                       {"properties": {"fontColor": couleur_mesure("[Colour status (API)]")}, "selector": {"metadata": qref("[Cell status (API)]")}}],
              sous_titre="Every level is exact: N, O, E and V are sums, so z needs no average of averages")
    p.note("read", 16, 618, 640, 90, "How to read z", [
        "A cell is red when |z| > 1.96: expected and observed leavers are too far apart for that group. "
        "Grey cells have fewer than 30 employees or 5 expected leavers."])
    p.barres("z_dept", "clusteredBarChart", 668, 244, 596, 150, "Standardized gap z by department", "Employees.Department", ["[z (API)]"],
             sous_titre="Red: outside the ±1.96 band · green: within · grey: too small to audit",
             noms={"Employees.Department": "Department", "[z (API)]": "z"}, points=couleur_par_mesure("[Colour status (API)]"), legende=False)
    p.barres("z_ot", "clusteredColumnChart", 668, 406, 292, 302, "z by overtime", "Employees.OverTime", ["[z (API)]"],
             noms={"Employees.OverTime": "Overtime", "[z (API)]": "z"}, points=couleur_par_mesure("[Colour status (API)]"), legende=False)
    p.barres("z_lvl", "clusteredColumnChart", 972, 406, 292, 302, "z by job level", "Employees.JobLevel", ["[z (API)]"],
             noms={"Employees.JobLevel": "Job level", "[z (API)]": "z"}, points=couleur_par_mesure("[Colour status (API)]"), legende=False)
    mobile(p, [[("etat", 76)], [("s_set", 84)], [("k_o", 70, "O · observed", 22), ("k_e", 70, "E · expected (API)", 22)],
               [("k_gap", 70, "O − E", 22), ("k_ratio", 70, "O / E", 22)], [("k_z", 70, "z = (O − E) / √V", 22)], [("read", 170)],
               [("z_dept", 240, "z by department", None, "Red: outside ±1.96 · green: within")], [("z_ot", 230)], [("z_lvl", 230)], [("mat", 420)]])
    return p


def page_cube():
    p = P("cube", "Cube audit and repair", "XP-Cube study: the additive measures N, O, E, V and what each recalibration policy leaves in the cells")
    y = 112
    p.segment("s_pol", "CubeScores.Policy", "Recalibration policy", 16, y, 300, 74, unique=True, defaut="LR-lin + Platt")
    p.segment("s_fold", "CubeScores.Fold", "Test fold (audit fold by fold)", 324, y, 240, 74, unique=True, defaut="Fold 1")
    for i, (m, t, c) in enumerate([("[N]", "N · individuals", NAVY), ("[O]", "O · observed", NAVY), ("[E]", "E · expected", BLUE), ("[V]", "V · variance", BLUE)]):
        p.kpi(f"k{i}", m, t, 576 + i * 138, y, 130, 74, taille=18, col=c)
    p.kpi("k_z", "[z]", "z (selection)", 1128, y, 136, 74, taille=18, couleur_texte_mesure="[Colour status]")
    noms = {"[Cell status]": "Status", "Employees.JobRole": "Job role", "[O - E]": "O − E", "Policies.Policy": "Policy", "[Dispersion by policy]": "Dispersion"}
    p.tableau("mat", 16, 198, 520, 362, "Cells of the cube: job roles", ["Employees.JobRole", "[N]", "[O]", "[E]", "[O - E]", "[z]", "[Cell status]"],
              noms=noms, tri=("[z]", "Descending"),
              formats=[{"properties": {"fontColor": couleur_mesure("[Colour status]")}, "selector": {"metadata": qref("[z]")}},
                       {"properties": {"fontColor": couleur_mesure("[Colour status]")}, "selector": {"metadata": qref("[Cell status]")}}],
              sous_titre="Out-of-fold scores of the study, one test fold at a time")
    p.note("read", 16, 572, 520, 136, "How to read this page", [
        "Choose a recalibration policy and a test fold.",
        "A policy repairs the cube when its dispersion comes close to 1 and no job role stays red (|z| > 1.96).",
        "Folds are audited one at a time: pooled folds would hide the errors."])
    p.barres("phi", "clusteredBarChart", 548, 198, 326, 510, "Dispersion by policy", "Policies.Policy", ["[Dispersion by policy]"],
             sous_titre="Mean of z² over job roles (1 = calibrated)", noms=noms,
             points=couleurs_series(("[Dispersion by policy]", VIOLET)), legende=False)
    p.barres("z_role", "clusteredBarChart", 886, 198, 378, 510, "z by job role, selected policy", "Employees.JobRole", ["[z]"],
             tri=("[z]", "Descending"), sous_titre="Red: outside ±1.96 · green: within · grey: too small",
             noms=noms, points=couleur_par_mesure("[Colour status]"), legende=False)
    mobile(p, [[("s_pol", 74)], [("s_fold", 74, "Test fold")], [("k0", 66, "N", 20), ("k1", 66, "O · observed", 20)],
               [("k2", 66, "E · expected", 20), ("k3", 66, "V · variance", 20)], [("k_z", 66, "z of the selection", 20)], [("read", 230)],
               [("phi", 320)], [("z_role", 340, "z by job role", None, "Red: outside ±1.96 · green: within")], [("mat", 420)]])
    return p


def page_mlops():
    p = P("mlops", "MLOps: the model in production", "Quality of the served model, online A/B test against the previous model, and input drift")
    p.etat()
    y = 148
    p.kpi("k_auc", "[ROC AUC (v9)]", "Test ROC AUC · v9", 16, y, 200, 84)
    p.kpi("k_brier", "[Brier score (v9)]", "Brier score · v9", 224, y, 200, 84)
    p.kpi("k_c9", "[Business cost (v9)]", "Cost · v9 (served)", 432, y, 200, 84, col=BLUE)
    p.kpi("k_c7", "[Business cost (v7)]", "Cost · v7 (previous)", 640, y, 200, 84, col=VIOLET)
    p.kpi("k_psi", "[Features above PSI 0.25]", "Features in drift", 848, y, 200, 84, col=TEAL)
    p.kpi("k_model", "[Model served]", "Model served now", 1056, y, 208, 84, col=TEAL)
    p.barres("errors", "clusteredColumnChart", 16, 244, 422, 226, "Errors on the 294 test profiles", "ModelMetrics.Metric", ["[Metric value]"],
             serie="ModelMetrics.Model", sous_titre="v9 misses more leavers, v7 raises more false alarms: similar cost",
             noms={"ModelMetrics.Metric": "Metric", "ModelMetrics.Model": "Model", "[Metric value]": "Profiles"})
    p.visuels[-1]["filterConfig"] = {"filters": [filtre_in("ModelMetrics", "Metric", ["Missed leavers", "False alarms", "Business cost"])]}
    p.barres("arms", "clusteredColumnChart", 450, 244, 422, 226, "Mean cost per profile in each arm", "AbArms.Arm", ["[Mean cost per profile]"],
             sous_titre="147 employees per arm, routed 50/50", noms={"AbArms.Arm": "Arm", "[Mean cost per profile]": "Mean cost"},
             points=couleurs_series(("[Mean cost per profile]", BLUE)), legende=False)
    p.tableau("ab", 16, 482, 560, 226, "Online A/B test: cost difference v7 − v9",
              ["AbTest.Design", "AbTest.Sample", "[Cost difference]", "[CI low]", "[CI high]"],
              noms={"AbTest.Design": "Design", "AbTest.Sample": "Employees", "[Cost difference]": "Difference", "[CI low]": "95% low", "[CI high]": "95% high"},
              sous_titre="Both intervals contain zero: no detectable difference", total=False)
    p.note("ops", 588, 482, 284, 226, "Measured in the pipeline", [
        "11 min 52 s from a drift to the alert.", "17 min 59 s from the drift to a new model in production.",
        "219 automated tests on every change.", "ONNX inference about 50 times faster.", "GitOps (Argo CD): a rollback is a commit."])
    p.barres("drift", "clusteredBarChart", 884, 244, 380, 464, "Input drift: 12 most shifted features", "Drift.Feature", ["[PSI]"],
             tri=("[PSI]", "Descending"), sous_titre="PSI, test set against training set · alert above 0.25",
             noms={"Drift.Feature": "Feature"}, points=couleurs_series(("[PSI]", TEAL)), legende=False)
    mobile(p, [[("etat", 76)], [("k_auc", 70, "Test ROC AUC", 22), ("k_brier", 70, "Brier score", 22)],
               [("k_c9", 70, "Cost · v9 (served)", 22), ("k_c7", 70, "Cost · v7 (previous)", 22)],
               [("k_psi", 70, "Features in drift", 22), ("k_model", 70, "Model served", 22)],
               [("errors", 280, "Errors on 294 test profiles")], [("arms", 240, "Mean cost per arm")], [("ab", 230, "A/B test: v7 − v9", None, "Both intervals contain zero: no difference")],
               [("drift", 360, "Input drift (PSI)")], [("ops", 290)]])
    return p


THEME = {
    "name": NOM, "dataColors": [BLUE, TEAL, VIOLET, NAVY, "#8C96A3", "#6FA8DC", "#7FD1C2", "#B5A3EC"],
    "foreground": TEXTE, "background": "#FFFFFF", "tableAccent": NAVY, "good": TEAL, "neutral": "#8C96A3", "bad": ALERTE,
    "maximum": NAVY, "center": BLUE, "minimum": "#DCE6F8",
    "textClasses": {"title": {"fontFace": "Segoe UI Semibold", "fontSize": 11, "color": TEXTE}, "label": {"fontFace": "Segoe UI", "fontSize": 10, "color": TEXTE},
                    "callout": {"fontFace": "Segoe UI Semibold", "fontSize": 24, "color": TEXTE}, "header": {"fontFace": "Segoe UI Semibold", "fontSize": 12, "color": TEXTE}},
    "visualStyles": {"page": {"*": {"background": [{"color": {"solid": {"color": FOND}}, "transparency": 0}], "outspace": [{"color": {"solid": {"color": FOND}}}]}},
                     "card": {"*": {"categoryLabels": [{"show": False}]}}, "slicer": {"*": {"data": [{"fontSize": 10}]}}},
}


def generer_rapport():
    if RAPPORT.exists():
        shutil.rmtree(RAPPORT)
    ecrire(RAPPORT / "definition.pbir", {"$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json", "version": "4.0",
                                         "datasetReference": {"byPath": {"path": f"../{NOM}.SemanticModel"}}})
    ecrire(RAPPORT / ".platform", {"$schema": f"{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json",
                                   "metadata": {"type": "Report", "displayName": NOM}, "config": {"version": "2.0", "logicalId": tag("logical", "rapport")}})
    d = RAPPORT / "definition"
    ecrire(d / "version.json", {"$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    (RAPPORT / "StaticResources" / "SharedResources" / "BaseThemes").mkdir(parents=True)
    shutil.copy(ICI / "CY24SU10.json", RAPPORT / "StaticResources" / "SharedResources" / "BaseThemes" / "CY24SU10.json")
    ecrire(RAPPORT / "StaticResources" / "RegisteredResources" / f"{NOM}.json", THEME)
    shutil.copy(SORTIE / "logo" / LOGO, RAPPORT / "StaticResources" / "RegisteredResources" / LOGO)
    ver = {"visual": "1.8.95", "report": "2.0.95", "page": "1.3.95"}
    ecrire(d / "report.json", {
        "$schema": f"{SCHEMA}/item/report/definition/report/3.0.0/schema.json",
        "themeCollection": {"baseTheme": {"name": "CY24SU10", "reportVersionAtImport": ver, "type": "SharedResources"},
                            "customTheme": {"name": f"{NOM}.json", "reportVersionAtImport": ver, "type": "RegisteredResources"}},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources", "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": f"{NOM}.json", "path": f"{NOM}.json", "type": "CustomTheme"}, {"name": LOGO, "path": LOGO, "type": "Image"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}})
    pages = [page_overview(), page_live(), page_served(), page_cube(), page_mlops()]
    ecrire(d / "pages" / "pages.json", {"$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
                                        "pageOrder": [p.id for p in pages], "activePageName": pages[0].id})
    for p in pages:
        dp = d / "pages" / p.id
        ecrire(dp / "page.json", {"$schema": f"{SCHEMA}/item/report/definition/page/2.0.0/schema.json", "name": p.id, "displayName": p.titre,
                                  "displayOption": "FitToPage", "height": 720, "width": 1280})
        for v in p.visuels:
            m = v.pop("_mobile", None)
            ecrire(dp / "visuals" / v["name"] / "visual.json", v)
            if m:
                ecrire(dp / "visuals" / v["name"] / "mobile.json", m)
    return pages


if __name__ == "__main__":
    generer_modele()
    pages = generer_rapport()
    ecrire(SORTIE / f"{NOM}.pbip", {"$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                                    "artifacts": [{"report": {"path": f"{NOM}.Report"}}], "settings": {"enableAutoRecovery": True}})
    ecrire(SORTIE / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n_generateur/__pycache__/\nlogo/_preview.png\n")
    print(f"{len(TABLES) + 1} tables, {len(MESURES)} mesures, {len(pages)} pages, {sum(len(p.visuels) for p in pages)} visuels -> {SORTIE}")
