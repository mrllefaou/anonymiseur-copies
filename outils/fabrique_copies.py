"""Fabrique de fausses copies scannées, pour tester l'anonymiseur sans données d'élèves.

Les noms sont inventés. Les copies imitent une copie Seyès française : lignes
violettes pâles, marge rouge, en-tête manuscrit (nom, prénom, classe à gauche,
matière et devoir au centre, « Code : … » à droite), deux traits tracés à la
main sous l'en-tête, puis du texte.

Usage :
    python outils/fabrique_copies.py DOSSIER_SORTIE [--polices police1.ttf ...]
"""
from __future__ import annotations

import argparse
import math
import random
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DPI = 150
A4 = (round(210 / 25.4 * DPI), round(297 / 25.4 * DPI))  # (largeur, hauteur)

PRENOMS = ["Léa", "Hugo", "Inès", "Nathan", "Chloé", "Yanis", "Manon", "Théo", "Jade", "Lucas"]
NOMS = ["Martin", "Bernard", "Durand", "Lefèvre", "Moreau", "Girard", "Roux", "Fournier", "Morel", "Garnier"]
CLASSES = ["T STI2D 2", "T STMG 1", "3e B", "Tle Maths C"]
ENCRES = [(20, 40, 140), (25, 25, 30), (30, 60, 170)]


def mm(v: float) -> int:
    return round(v / 25.4 * DPI)


@dataclass
class Verite:
    """Ce que le test doit retrouver : boîte du nom (à masquer) et du code (à garder)."""
    nom: tuple[int, int, int, int] | None = None
    code: tuple[int, int, int, int] | None = None
    traits: bool = True
    zones_nom: list[tuple[int, int, int, int]] = field(default_factory=list)


def _police(chemins: list[str], taille: int) -> ImageFont.ImageFont:
    for c in chemins:
        try:
            return ImageFont.truetype(c, taille)
        except OSError:
            continue
    return ImageFont.load_default(taille)


def page_seyes(rng: random.Random) -> Image.Image:
    w, h = A4
    img = Image.new("RGB", (w, h), (252, 252, 250))
    d = ImageDraw.Draw(img)
    pas = mm(2)
    y = mm(20)
    i = 0
    while y < h - mm(8):
        forte = i % 4 == 0
        d.line([(0, y), (w, y)], fill=(175, 160, 215) if forte else (205, 200, 232), width=2 if forte else 1)
        y += pas
        i += 1
    for x in range(mm(36), w, mm(8)):
        d.line([(x, mm(20)), (x, h - mm(8))], fill=(215, 210, 238), width=1)
    marge = mm(30)
    d.line([(marge, 0), (marge, h)], fill=(225, 80, 95), width=2)
    return img


def ecrire(d: ImageDraw.ImageDraw, xy, texte, police, encre, rng) -> tuple[int, int, int, int]:
    x, y = xy
    x0, y0 = x, y
    for mot in texte.split(" "):
        dy = rng.randint(-2, 2)
        d.text((x, y + dy), mot, font=police, fill=encre)
        bb = d.textbbox((x, y + dy), mot, font=police)
        x = bb[2] + police.size // 3
    bb_total = d.textbbox((x0, y0), texte, font=police)
    return (x0, bb_total[1] - 3, x, bb_total[3] + 3)


def trait_main(d: ImageDraw.ImageDraw, x0, x1, y, encre, rng):
    pts = []
    n = 40
    for k in range(n + 1):
        x = x0 + (x1 - x0) * k / n
        pts.append((x, y + 2.0 * math.sin(k / 3.0 + rng.random()) + rng.uniform(-0.8, 0.8)))
    d.line(pts, fill=encre, width=3)


def texte_libre(d, y, y_max, police, encre, rng):
    lignes = ["Exercice 1", "1) b   2) a   3) c", "Exercice 2", "P(D) = 76 / 2000 = 0,038",
              "donc il y a 3,8 % de chance", "b) P(L ∩ D) = 36 / 1200 = 0,03", "Exercice 3",
              "f'(x) = 3x² - 4x + 1", "Δ = 16 - 12 = 4 donc deux racines", "x1 = 1/3 et x2 = 1"]
    i = 0
    while y < y_max:
        ecrire(d, (mm(36) + rng.randint(0, 20), y), lignes[i % len(lignes)], police, encre, rng)
        y += mm(8) * rng.choice([1, 1, 2])
        i += 1


def copie_page1(rng, polices, variante="normale") -> tuple[Image.Image, Verite]:
    img = page_seyes(rng)
    d = ImageDraw.Draw(img)
    encre = rng.choice(ENCRES)
    p = _police(polices, mm(6.5))
    v = Verite()
    w, _ = A4
    prenom, nom = rng.choice(PRENOMS), rng.choice(NOMS)
    classe = rng.choice(CLASSES)
    y0 = mm(22)
    if variante == "nom_centre_gauche":
        x_nom = mm(55)
    else:
        x_nom = mm(36) + rng.randint(0, mm(4))
    b1 = ecrire(d, (x_nom, y0), f"{nom.upper()} {prenom}", p, encre, rng)
    b2 = ecrire(d, (x_nom, y0 + mm(8)), classe, p, encre, rng)
    v.zones_nom = [b1, b2]
    v.nom = (min(b1[0], b2[0]), b1[1], max(b1[2], b2[2]), b2[3])
    ecrire(d, (w // 2 - mm(14), y0), "Mathématiques", p, encre, rng)
    ecrire(d, (w // 2 - mm(10), y0 + mm(8)), f"Devoir {rng.randint(1, 6)}", p, encre, rng)
    if variante != "sans_code":
        code = f"{rng.choice('ABCDEFGH')}-{rng.randint(10, 99)}"
        v.code = ecrire(d, (w - mm(52), y0), f"Code : {code}", p, encre, rng)
    y_trait = y0 + mm(24)
    if variante == "sans_traits":
        v.traits = False
        y_texte = y0 + mm(24)
    else:
        trait_main(d, mm(34), w - mm(12), y_trait, encre, rng)
        trait_main(d, mm(34), w - mm(12), y_trait + mm(16), encre, rng)
        y_texte = y_trait + mm(24)
    texte_libre(d, y_texte, A4[1] - mm(30), p, encre, rng)
    return img, v


def copie_suite(rng, polices) -> Image.Image:
    img = page_seyes(rng)
    d = ImageDraw.Draw(img)
    texte_libre(d, mm(24), A4[1] - mm(30), _police(polices, mm(6.5)), rng.choice(ENCRES), rng)
    return img


def page_vierge(rng) -> Image.Image:
    return page_seyes(rng)


def scanner(img: Image.Image, rng: random.Random, gris: bool = False) -> Image.Image:
    """Imite un scan : légère rotation, flou, bruit, teinte."""
    angle = rng.uniform(-0.8, 0.8)
    img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=(250, 250, 248))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    a = np.asarray(img).astype(np.int16)
    a += np.random.default_rng(rng.randint(0, 10**6)).integers(-6, 7, a.shape, dtype=np.int16)
    a = np.clip(a, 0, 255).astype(np.uint8)
    img = Image.fromarray(a)
    if gris:
        img = img.convert("L").convert("RGB")
    return img


def vers_pdf(pages: list[Image.Image], chemin: Path) -> None:
    pages[0].save(chemin, save_all=True, append_images=pages[1:], resolution=DPI, quality=85)


def copie_double(rng, polices, variante="normale", verso_retourne=False, recto_retourne=False):
    """Renvoie (face_recto, face_verso, verite_page1) au format A3 paysage."""
    p1, v = copie_page1(rng, polices, variante)
    p2, p3, p4 = copie_suite(rng, polices), copie_suite(rng, polices), page_vierge(rng)
    w, h = A4
    recto = Image.new("RGB", (2 * w, h), (252, 252, 250))
    recto.paste(p4, (0, 0))
    recto.paste(p1, (w, 0))
    verso = Image.new("RGB", (2 * w, h), (252, 252, 250))
    verso.paste(p2, (0, 0))
    verso.paste(p3, (w, 0))
    if recto_retourne:
        recto = recto.rotate(180)
    if verso_retourne:
        verso = verso.rotate(180)
    return recto, verso, v


def fabriquer_lot(sortie: Path, polices: list[str], graine: int = 7) -> list[dict]:
    """Crée un lot varié et renvoie la description de chaque fichier."""
    rng = random.Random(graine)
    sortie.mkdir(parents=True, exist_ok=True)
    infos = []
    cas_simples = [("normale", False), ("normale", True), ("nom_centre_gauche", False),
                   ("sans_code", False), ("sans_traits", False)]
    for i, (variante, retourne) in enumerate(cas_simples, 1):
        p1, v = copie_page1(rng, polices, variante)
        p2 = copie_suite(rng, polices)
        if retourne:
            p1, p2 = p1.rotate(180), p2.rotate(180)
        pages = [scanner(p, rng, gris=(i == 2)) for p in (p1, p2)]
        f = sortie / f"simple_{i:02d}_{variante}{'_retournee' if retourne else ''}.pdf"
        vers_pdf(pages, f)
        infos.append({"fichier": f.name, "type": "simple", "variante": variante, "retourne": retourne, "verite": v})
    cas_doubles = [(False, False), (True, False), (False, True)]
    for i, (vr, rr) in enumerate(cas_doubles, 1):
        recto, verso, v = copie_double(rng, polices, verso_retourne=vr, recto_retourne=rr)
        f = sortie / f"double_{i:02d}{'_verso_retourne' if vr else ''}{'_recto_retourne' if rr else ''}.pdf"
        vers_pdf([scanner(recto, rng), scanner(verso, rng)], f)
        infos.append({"fichier": f.name, "type": "double", "verite": v})
    # Un gros PDF qui mélange trois copies simples de deux pages, comme un scan en chargeur.
    pages = []
    for _ in range(3):
        p1, _v = copie_page1(rng, polices)
        pages += [scanner(p1, rng), scanner(copie_suite(rng, polices), rng)]
    vers_pdf(pages, sortie / "lot_trois_copies.pdf")
    infos.append({"fichier": "lot_trois_copies.pdf", "type": "lot", "copies": 3})
    return infos


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sortie", type=Path)
    ap.add_argument("--polices", nargs="*", default=[])
    ap.add_argument("--graine", type=int, default=7)
    a = ap.parse_args()
    for info in fabriquer_lot(a.sortie, a.polices, a.graine):
        print(info["fichier"])


if __name__ == "__main__":
    main()
