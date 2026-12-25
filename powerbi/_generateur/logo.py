# -*- coding: utf-8 -*-
"""Logo AttriCube : un cube (les trois faces = données, modèle, audit) traversé par une courbe de risque.
Usage : python logo.py  ->  ../logo/attricube_mark.png, attricube_mark_white.png, attricube_logo.png, attricube_logo_white.png
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "logo"
OUT.mkdir(exist_ok=True)
NAVY, BLUE, TEAL, VIOLET, WHITE = "#1F3A5F", "#3B6FD4", "#19A88F", "#7A5BD6", "#FFFFFF"
S = 4          # sur-échantillonnage


def mark(size=512, white=False):
    n = size * S
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy, r = n / 2, n / 2, n * 0.44
    p = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in (-90, -30, 30, 90, 150, 210)]
    top, tr, br, bot, bl, tl = p
    c = (cx, cy)
    g = n * 0.012                                  # espace entre les faces
    def face(pts, col):
        mx = sum(x for x, _ in pts) / 4; my = sum(y for _, y in pts) / 4
        d.polygon([(x + (mx - x) * g / r * 1.6, y + (my - y) * g / r * 1.6) for x, y in pts], fill=col)
    if white:
        face([top, tr, c, tl], (255, 255, 255, 255)); face([tl, c, bot, bl], (255, 255, 255, 200)); face([c, tr, br, bot], (255, 255, 255, 140))
    else:
        face([top, tr, c, tl], TEAL); face([tl, c, bot, bl], BLUE); face([c, tr, br, bot], NAVY)
    # courbe de risque sur la face avant gauche et droite : trois points qui montent
    pts = [(cx - r * 0.62, cy + r * 0.42), (cx - r * 0.30, cy + r * 0.52), (cx + r * 0.02, cy + r * 0.30), (cx + r * 0.34, cy + r * 0.34), (cx + r * 0.62, cy + r * 0.02)]
    col = NAVY if white else WHITE
    d.line(pts, fill=col, width=int(n * 0.028), joint="curve")
    for x, y in pts[1:]:
        rr = n * 0.026
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=col)
    return im.resize((size, size), Image.LANCZOS)


def wordmark(white=False, h=160):
    m = mark(h, white)
    f1 = ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", int(h * 0.50))
    f2 = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", int(h * 0.17))
    w = h + int(h * 0.18) + int(f1.getlength("AttriCube")) + int(h * 0.1)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    im.alpha_composite(m, (0, 0))
    d = ImageDraw.Draw(im)
    x = h + int(h * 0.18)
    d.text((x, h * 0.10), "Attri", font=f1, fill=WHITE if white else NAVY)
    d.text((x + f1.getlength("Attri"), h * 0.10), "Cube", font=f1, fill=(255, 255, 255, 200) if white else TEAL)
    d.text((x + 2, h * 0.70), "PREDICT  ·  AUDIT  ·  EXPLAIN", font=f2, fill=(255, 255, 255, 190) if white else "#5B6470")
    return im


mark().save(OUT / "attricube_mark.png")
mark(white=True).save(OUT / "attricube_mark_white.png")
wordmark().save(OUT / "attricube_logo.png")
wordmark(True).save(OUT / "attricube_logo_white.png")
prev = Image.new("RGB", (1100, 240), "#FFFFFF")
prev.paste(Image.new("RGB", (550, 240), NAVY), (550, 0))
a = wordmark(); b = wordmark(True)
prev.paste(a, (30, 40), a); prev.paste(b, (580, 40), b)
prev.save(OUT / "_preview.png")
