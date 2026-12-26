# -*- coding: utf-8 -*-
"""Briques communes pour écrire un projet Power BI (PBIP : modèle TMDL + rapport PBIR).
Reprises du générateur du projet FireWatch BI (même autrice), déjà ouvert avec succès dans Power BI Desktop.
"""
import hashlib
import json
import shutil
import uuid
from pathlib import Path

# Palette AttriCube (froide : bleu nuit, bleu, vert d'eau, violet)
NAVY, BLUE, TEAL, VIOLET = "#1F3A5F", "#3B6FD4", "#19A88F", "#7A5BD6"
ALERTE, FOND = "#D1495B", "#F4F6FA"
ACCENT, NEUTRE, TEXTE, GRIS_DOUX, GRILLE = NAVY, "#8C96A3", "#1F2933", "#5B6470", "#E3E7EC"
MESURES = []          # rempli par generer_pbip.py : (dossier, nom, expression, format, description)

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
NS = uuid.UUID("3d0b8a4e-7c1f-4f6a-9e21-5b7a2c9d4e10")


def tag(*cles):
    return str(uuid.uuid5(NS, "/".join(cles)))


def ident(*cles):
    return hashlib.md5("/".join(cles).encode("utf-8")).hexdigest()[:20]


def ecrire(chemin, contenu):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(contenu, str):
        contenu = json.dumps(contenu, ensure_ascii=False, indent=2)
    chemin.write_text(contenu, encoding="utf-8", newline="\n")



def q(nom):
    """Nom TMDL entre apostrophes si nécessaire."""
    if nom.replace("_", "").isalnum() and nom.isascii() and not nom[0].isdigit():
        return nom
    return "'" + nom.replace("'", "''") + "'"



def tmdl_mesures():
    lignes = ["table Indicators", f"\tlineageTag: {tag('table', 'Measures')}", ""]
    for dossier, nom, expr, fmt, desc in MESURES:
        if desc:
            lignes.append(f"\t/// {desc}")
        if "\n" in expr:
            lignes.append(f"\tmeasure {q(nom)} = ```")
            for l in expr.split("\n"):
                lignes.append("\t\t\t" + l)
            lignes.append("\t\t\t```")
        else:
            lignes.append(f"\tmeasure {q(nom)} = {expr}")
        if fmt:
            lignes.append(f"\t\tformatString: {fmt}")
        lignes.append(f"\t\tdisplayFolder: {dossier}")
        lignes.append(f"\t\tlineageTag: {tag('measure', nom)}")
        lignes.append("")
    lignes += ["\tcolumn Colonne", "\t\tdataType: string", "\t\tisHidden",
               f"\t\tlineageTag: {tag('col', 'Measures', 'Colonne')}", "\t\tsummarizeBy: none",
               "\t\tsourceColumn: Colonne", "", "\t\tannotation SummarizationSetBy = Automatic", "",
               "\tpartition Indicators = m", "\t\tmode: import", "\t\tsource =",
               '\t\t\t\tlet\n\t\t\t\t    Source = #table(type table [Colonne = text], {})\n\t\t\t\tin\n\t\t\t\t    Source',
               "", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(lignes)


V_VISUEL = f"{SCHEMA}/item/report/definition/visualContainer/2.7.0/schema.json"


def lit(v):
    """Valeur littérale PBIR."""
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}


def couleur(v):
    return {"solid": {"color": lit(v)}}


def couleur_mesure(m):
    return {"solid": {"color": {"expr": champ(m)}}}


def champ(ref):
    """'Table.Colonne' pour une colonne, '[Mesure]' pour une mesure."""
    if ref.startswith("["):
        return {"Measure": {"Expression": {"SourceRef": {"Entity": "Indicators"}}, "Property": ref[1:-1]}}
    t, c = ref.split(".", 1)
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}


def qref(ref):
    return "Indicators." + ref[1:-1] if ref.startswith("[") else ref


def projection(ref, nom=None, active=False):
    p = {"field": champ(ref), "queryRef": qref(ref), "nativeQueryRef": qref(ref).split(".", 1)[1]}
    if nom:
        p["displayName"] = nom
    if active:
        p["active"] = True
    return p


def conteneur(titre=None, fond=None, bordure=True, sous_titre=None, ombre=False):
    o = {}
    if titre:
        o["title"] = [{"properties": {"show": lit(True), "text": lit(titre), "fontSize": lit(11),
                                      "fontColor": couleur(TEXTE), "bold": lit(True),
                                      "fontFamily": lit("Segoe UI Semibold")}}]
    else:
        o["title"] = [{"properties": {"show": lit(False)}}]
    if sous_titre:
        o["subTitle"] = [{"properties": {"show": lit(True), "text": lit(sous_titre), "fontSize": lit(9),
                                         "fontColor": couleur(GRIS_DOUX),
                                         "fontFamily": lit("Segoe UI")}}]
    o["background"] = [{"properties": {"show": lit(True), "color": couleur(fond or "#FFFFFF"),
                                       "transparency": lit(0)}}]
    o["border"] = [{"properties": {"show": lit(bordure), "color": couleur("#DDE3EA"), "radius": lit(8)}}]
    o["dropShadow"] = [{"properties": {"show": lit(ombre), "color": couleur("#00000020"),
                                       "position": lit("Outer"), "preset": lit("BottomRight"),
                                       "transparency": lit(70)}}]
    o["padding"] = [{"properties": {"top": lit(8), "bottom": lit(8), "left": lit(12), "right": lit(12)}}]
    return o


class Page:
    def __init__(self, nom, titre, sous_titre):
        self.nom = nom
        self.id = ident("page", nom)
        self.titre = titre
        self.visuels = []
        self.forme("hdr_bar", 0, 0, 1280, 56, ACCENT)
        self.texte(f"{titre}", 16, 8, 900, 32, taille=18, gras=True, couleur_t="#FFFFFF")
        self.texte(sous_titre, 16, 36, 1000, 20, taille=10, couleur_t="#FFFFFF99")

    def ajouter(self, cle, x, y, w, h, visual, vco=None, filtres=None):
        v = {"$schema": V_VISUEL, "name": ident(self.nom, cle),
             "position": {"x": x, "y": y, "z": len(self.visuels) * 1000, "height": h, "width": w,
                          "tabOrder": len(self.visuels) * 1000},
             "visual": visual}
        if vco:
            v["visual"]["visualContainerObjects"] = vco
        v["visual"].setdefault("drillFilterOtherVisuals", True)
        if filtres:
            v["filterConfig"] = {"filters": filtres}
        self.visuels.append(v)
        return v

    def forme(self, cle, x, y, w, h, couleur_f, opacite=0):
        self.ajouter(cle, x, y, w, h, {
            "visualType": "shape",
            "objects": {
                "general": [{"properties": {"shape": lit("rectangle")}}],
                "fill": [{"properties": {"show": lit(False)}}, {"properties": {"show": lit(False)}, "selector": {"id": "default"}}],
                "line": [{"properties": {"show": lit(False)}}],
                "rotation": [{"properties": {"angle": lit(0)}}],
            }}, vco={"background": [{"properties": {"show": lit(True), "color": couleur(couleur_f), "transparency": lit(opacite)}}],
                     "border": [{"properties": {"show": lit(False)}}],
                     "dropShadow": [{"properties": {"show": lit(False)}}]})

    def texte(self, texte, x, y, w, h, taille=11, gras=False, couleur_t=TEXTE):
        style = {"fontSize": f"{taille}pt", "color": couleur_t}
        if gras:
            style["fontWeight"] = "bold"
        self.ajouter(f"texte{len(self.visuels)}", x, y, w, h, {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": [
                {"textRuns": [{"value": texte, "textStyle": style}]}]}}]},
        }, vco={"background": [{"properties": {"show": lit(False)}}],
                "border": [{"properties": {"show": lit(False)}}]})

    def carte(self, cle, mesure, titre, x, y, w=200, h=96, taille=24, couleur_v=None, fond=None, couleur_fond_mesure=None,
              couleur_texte_mesure=None, retour=False, accent_gauche=None):
        labels = {"fontSize": lit(taille), "color": couleur(couleur_v or TEXTE),
                  "fontFamily": lit("Segoe UI Semibold")}
        if couleur_texte_mesure:
            labels["color"] = couleur_mesure(couleur_texte_mesure)
        if retour:
            labels["wordWrap"] = lit(True)
            labels["fontFamily"] = lit("Segoe UI")
        objets = {"labels": [{"properties": labels}],
                  "categoryLabels": [{"properties": {"show": lit(False)}}]}
        vco = conteneur(titre, fond, ombre=False)
        if couleur_fond_mesure:
            vco["background"] = [{"properties": {"show": lit(True), "color": couleur_mesure(couleur_fond_mesure),
                                                 "transparency": lit(0)}}]
        return self.ajouter(cle, x, y, w, h, {
            "visualType": "card",
            "query": {"queryState": {"Values": {"projections": [projection(mesure)]}}},
            "objects": objets}, vco=vco)

    def segment(self, cle, colonne, titre, x, y, w=220, h=64, liste=False, unique=False, defaut=None):
        objets = {"data": [{"properties": {"mode": lit("Basic" if liste else "Dropdown")}}],
                  "header": [{"properties": {"show": lit(False)}}]}
        if unique:
            objets["selection"] = [{"properties": {"singleSelect": lit(True)}}]
        if defaut:
            t, c = colonne.split(".", 1)
            objets["general"] = [{"properties": {"filter": {"filter": {
                "Version": 2, "From": [{"Name": "s", "Entity": t, "Type": 0}],
                "Where": [{"Condition": {"In": {
                    "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": c}}],
                    "Values": [[{"Literal": {"Value": "'" + defaut.replace("'", "''") + "'"}}]]}}}]}}}}]
        return self.ajouter(cle, x, y, w, h, {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [projection(colonne, active=True)]}}},
            "objects": objets}, vco=conteneur(titre))

    def graphique(self, cle, type_v, x, y, w, h, titre, categorie, valeurs, serie=None, tri=None,
                  sous_titre=None, objets=None, noms=None, ref_line=None):
        noms = noms or {}
        qs = {"Category": {"projections": [projection(categorie, noms.get(categorie), active=True)]},
              "Y": {"projections": [projection(v, noms.get(v)) for v in valeurs]}}
        if serie:
            qs["Series"] = {"projections": [projection(serie, noms.get(serie))]}
        query = {"queryState": qs}
        if tri:
            ref, sens = tri
            query["sortDefinition"] = {"sort": [{"field": champ(ref), "direction": sens}], "isDefaultSort": False}
        obj_defaut = {}
        if type_v in ("lineChart", "areaChart"):
            obj_defaut = {
                "legend": [{"properties": {"show": lit(bool(serie)), "position": lit("Bottom"),
                                           "fontSize": lit(9), "fontColor": couleur(NEUTRE)}}],
                "categoryAxis": [{"properties": {"show": lit(True), "fontSize": lit(9),
                                                 "fontColor": couleur(NEUTRE), "gridlineShow": lit(False)}}],
                "valueAxis": [{"properties": {"show": lit(True), "fontSize": lit(9),
                                              "fontColor": couleur(NEUTRE), "gridlineShow": lit(True),
                                              "gridlineStyle": lit(1), "gridlineColor": couleur(GRILLE)}}],
                "lineStyles": [{"properties": {"strokeWidth": lit(3), "showMarker": lit(True),
                                               "markerSize": lit(4)}}],
            }
        elif type_v in ("clusteredColumnChart", "clusteredBarChart", "stackedColumnChart"):
            obj_defaut = {
                "legend": [{"properties": {"show": lit(bool(serie)), "position": lit("Bottom"),
                                           "fontSize": lit(9), "fontColor": couleur(NEUTRE)}}],
                "categoryAxis": [{"properties": {"show": lit(True), "fontSize": lit(9),
                                                 "fontColor": couleur(NEUTRE)}}],
                "valueAxis": [{"properties": {"show": lit(True), "fontSize": lit(9),
                                              "fontColor": couleur(NEUTRE), "gridlineShow": lit(True),
                                              "gridlineStyle": lit(1), "gridlineColor": couleur(GRILLE)}}],
                "labels": [{"properties": {"show": lit(True), "fontSize": lit(9),
                                           "color": couleur(GRIS_DOUX)}}],
            }
        if ref_line is not None:
            val, label, col = ref_line
            obj_defaut.setdefault("referenceLine", []).append(
                {"properties": {"show": lit(True), "value": lit(val), "lineColor": couleur(col),
                                "transparency": lit(30), "style": lit(1),
                                "labelText": lit(label), "fontSize": lit(9), "horizontalPosition": lit("Left"),
                                "fontColor": couleur(col)}})
        obj_defaut.update(objets or {})
        visual = {"visualType": type_v, "query": query, "objects": obj_defaut}
        return self.ajouter(cle, x, y, w, h, visual, vco=conteneur(titre, sous_titre=sous_titre))

    def tableau(self, cle, x, y, w, h, titre, colonnes, noms=None, tri=None, formats=None, sous_titre=None,
                type_v="tableEx", lignes=None, colonnes_mat=None, total=True):
        noms = noms or {}
        if type_v == "pivotTable":
            qs = {"Rows": {"projections": [projection(r, noms.get(r), active=True) for r in lignes]},
                  "Columns": {"projections": [projection(c, noms.get(c), active=True) for c in colonnes_mat]},
                  "Values": {"projections": [projection(c, noms.get(c)) for c in colonnes]}}
        else:
            qs = {"Values": {"projections": [projection(c, noms.get(c)) for c in colonnes]}}
        query = {"queryState": qs}
        if tri:
            ref, sens = tri
            query["sortDefinition"] = {"sort": [{"field": champ(ref), "direction": sens}], "isDefaultSort": False}
        objets = {"grid": [{"properties": {"textSize": lit(10), "gridVertical": lit(False),
                                          "gridHorizontal": lit(True), "gridHorizontalColor": couleur(GRILLE),
                                          "rowPadding": lit(4), "outlineWeight": lit(0)}}],
                  "columnHeaders": [{"properties": {"fontSize": lit(10), "bold": lit(True),
                                                    "fontColor": couleur(TEXTE), "backColor": couleur("#EEF2F7"),
                                                    "outline": lit("None")}}],
                  "total": [{"properties": {"totals": lit(total)}}]}
        if formats:
            objets["values"] = formats
        if type_v == "pivotTable":
            objets["subTotals"] = [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}]
        return self.ajouter(cle, x, y, w, h, {"visualType": type_v, "query": query, "objects": objets},
                            vco=conteneur(titre, sous_titre=sous_titre))

    def bandeau(self, y=64):
        """Bandeau d'état des données (couleur selon la fraîcheur)."""
        self.carte("bandeau", "[Message état des données]", None, 16, y, 1248, 36, taille=10,
                   couleur_v="#FFFFFF", couleur_fond_mesure="[Couleur état des données]", retour=True)


def format_cellule(colonne, fond, texte):
    """Mise en forme conditionnelle d'une colonne (fond + texte) par des mesures de couleur."""
    return {"properties": {"backColor": couleur_mesure(fond), "fontColor": couleur_mesure(texte)},
            "selector": {"metadata": qref(colonne)}}
