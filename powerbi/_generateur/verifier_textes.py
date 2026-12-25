# -*- coding: utf-8 -*-
"""Contrôle que les textes du rapport tiennent dans leur cadre (bureau et mobile).

Mesure avec les polices Segoe UI les titres, sous-titres et zones de texte de chaque visuel, et signale
tout texte plus large que son cadre (un titre trop long est coupé par « … » dans Power BI).
Usage : python verifier_textes.py     (code de sortie 1 s'il reste un dépassement)
"""
import json
import sys
from pathlib import Path

from PIL import ImageFont

RACINE = Path(__file__).resolve().parent.parent / "AttriCube.Report" / "definition" / "pages"
POLICES = {}


def largeur(texte, pt, gras=False):
    cle = (pt, gras)
    if cle not in POLICES:
        POLICES[cle] = ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf" if gras else "C:/Windows/Fonts/segoeui.ttf", round(pt * 96 / 72 * 10))
    return POLICES[cle].getlength(texte) / 10


def val(prop):
    v = prop["expr"]["Literal"]["Value"]
    return v[1:-1].replace("''", "'") if v.startswith("'") else (v == "true" if v in ("true", "false") else float(v.rstrip("D")))


def titres(vco):
    out = {}
    for cle in ("title", "subTitle"):
        for bloc in (vco or {}).get(cle, []):
            p = bloc["properties"]
            if "text" in p and ("show" not in p or val(p["show"])):
                out[cle] = (val(p["text"]), val(p["fontSize"]) if "fontSize" in p else None)
    return out


problemes, n = [], 0
for page in sorted(RACINE.iterdir()):
    if not page.is_dir():
        continue
    nom_page = json.loads((page / "page.json").read_text(encoding="utf-8"))["displayName"]
    for vdir in sorted((page / "visuals").iterdir()):
        v = json.loads((vdir / "visual.json").read_text(encoding="utf-8"))
        bureau = titres(v["visual"].get("visualContainerObjects"))
        vues = [("desktop", v["position"], bureau)]
        if (vdir / "mobile.json").exists():
            m = json.loads((vdir / "mobile.json").read_text(encoding="utf-8"))
            t = dict(bureau)
            for k, (txt, pt) in titres(m.get("visualContainerObjects")).items():
                t[k] = (txt, pt or bureau.get(k, (None, 11))[1])
            for k, blocs in (m.get("visualContainerObjects") or {}).items():       # titre ou sous-titre masqué sur mobile
                if k in t and "show" in blocs[0]["properties"] and not val(blocs[0]["properties"]["show"]):
                    del t[k]
            vues.append(("mobile", m["position"], t))
        for vue, pos, t in vues:
            dispo = pos["width"] - 24 - (24 if v["visual"]["visualType"] not in ("card", "textbox", "slicer") else 0)   # marges + icônes d'en-tête
            for cle, (txt, pt) in t.items():
                n += 1
                w = largeur(txt, pt or 11, gras=(cle == "title"))
                if w > dispo:
                    problemes.append(f"{vue:7s} | {nom_page[:22]:22s} | {cle:8s} | {w:5.0f} > {dispo:4.0f} px | {txt}")
            if v["visual"]["visualType"] == "textbox":
                paras = val_p = v["visual"]["objects"]["general"][0]["properties"]["paragraphs"]
                lignes, haut = 0, 0.0
                for para in paras:
                    run = para["textRuns"][0]
                    pt = float(run["textStyle"]["fontSize"].rstrip("pt"))
                    gras = run["textStyle"].get("fontWeight") == "bold"
                    k = max(1, -(-int(largeur(run["value"], pt, gras)) // max(1, int(pos["width"] - 30))))
                    if len(paras) == 1 and vue == "desktop":
                        k = 1 if largeur(run["value"], pt, gras) <= pos["width"] - 10 else 2
                    lignes += k
                    haut += k * pt * 96 / 72 * 1.4
                n += 1
                entete = 34 if "title" in t else 6
                if haut + entete > pos["height"]:
                    problemes.append(f"{vue:7s} | {nom_page[:22]:22s} | textbox  | {haut + entete:5.0f} > {pos['height']:4.0f} px de haut | {paras[0]['textRuns'][0]['value'][:50]}")

print(f"{n} textes mesurés, {len(problemes)} dépassement(s)")
for p in problemes:
    print(p)
sys.exit(1 if problemes else 0)
