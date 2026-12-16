"""Repérage de l'en-tête, du nom et du code sur une page, par traitement d'image classique (sans IA).

Principe, pour une copie présentée normalement :
  - l'encre (stylo) est bien plus foncée que les lignes Seyès imprimées ;
  - sous l'en-tête, l'élève trace deux longs traits horizontaux ;
  - au-dessus, à gauche : nom, prénom, classe (à masquer) ;
    au centre : matière et devoir (gardés, sauf option) ;
    à droite : « Code : … » (gardé).
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .modele import Rect


@dataclass
class Reglages:
    """Réglages de la détection. Les longueurs sont en fraction de la largeur ou hauteur de page."""
    seuil_encre: int = 135  # niveau de gris sous lequel un pixel est considéré comme de l'encre
    longueur_trait: float = 0.40  # un trait d'en-tête couvre au moins 40 % de la largeur
    zone_recherche_traits: float = 0.45  # les traits sont cherchés dans le haut de la page
    hauteur_repli: float = 0.13  # sans traits, l'en-tête est supposé occuper ce haut de page
    garder_code: bool = True  # laisser visible le bloc tout à droite de l'en-tête
    masquer_titre: bool = False  # masquer aussi le bloc centré (matière, devoir)
    marge_mm: float = 3.0  # marge ajoutée autour du bandeau
    dpi: int = 150


@dataclass
class ResultatEntete:
    bandeaux: list[Rect]
    zone_code: Rect | None
    traits_trouves: bool
    y_trait: int | None
    blocs: list[tuple[Rect, str]]  # pour le débogage : (boîte, rôle)


def masque_encre(rgb: np.ndarray, seuil: int) -> np.ndarray:
    """Pixels d'encre (255) : foncés. Les lignes Seyès et la marge rouge, claires, sont écartées."""
    gris = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    r = rgb[..., 0].astype(np.int16)
    g = rgb[..., 1].astype(np.int16)
    b = rgb[..., 2].astype(np.int16)
    rouge = (r - g > 50) & (r - b > 30)  # marge rouge (et stylo rouge du correcteur)
    masque = ((gris < seuil) & ~rouge).astype(np.uint8) * 255
    # Sur un scan en niveaux de gris, la marge devient un long trait vertical foncé : on l'enlève.
    h = masque.shape[0]
    epais = cv2.dilate(masque, np.ones((1, 9), np.uint8))  # tolère une feuille un peu penchée
    verticales = cv2.morphologyEx(epais, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, h // 6)))
    masque = cv2.bitwise_and(masque, cv2.bitwise_not(verticales))
    # Un scan a souvent un liseré sombre sur les bords : on l'ignore.
    h, w = masque.shape
    bx, by = int(w * 0.015), int(h * 0.01)
    masque[:by, :] = 0
    masque[h - by:, :] = 0
    masque[:, :bx] = 0
    masque[:, w - bx:] = 0
    return masque


def traits_horizontaux(encre: np.ndarray, reglages: Reglages) -> list[int]:
    """Ordonnées (y) des longs traits horizontaux tracés à la main, de haut en bas."""
    h, w = encre.shape
    zone = encre[: int(h * reglages.zone_recherche_traits)]
    # Un trait à main levée ondule : on l'épaissit verticalement avant de chercher les longues lignes.
    epais = cv2.dilate(zone, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 7)))
    longueur = max(20, int(w * reglages.longueur_trait * 0.6))
    lignes = cv2.morphologyEx(epais, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (longueur, 1)))
    # Petits trous dans le trait : on referme horizontalement.
    lignes = cv2.morphologyEx(lignes, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (int(w * 0.05), 1)))
    n, _, stats, _ = cv2.connectedComponentsWithStats(lignes)
    ys = []
    for i in range(1, n):
        x, y, ww, hh, _ = stats[i]
        if ww >= w * reglages.longueur_trait and hh < h * 0.03:
            ys.append(y + hh // 2)
    ys.sort()
    # Fusionne les détections très proches (le même trait).
    fusion: list[int] = []
    for y in ys:
        if fusion and y - fusion[-1] < h * 0.008:
            continue
        fusion.append(y)
    return fusion


def _blocs_encre(encre: np.ndarray, y_bas: int, dpi: int) -> list[Rect]:
    """Blocs de texte manuscrit au-dessus de y_bas (mots regroupés en blocs)."""
    zone = encre[:y_bas]
    if zone.size == 0:
        return []
    mm = dpi / 25.4
    # Regroupe les lettres en mots puis en blocs (lignes d'un même groupe, ex. nom + classe).
    noyau = cv2.getStructuringElement(cv2.MORPH_RECT, (int(9 * mm), int(5 * mm)))
    groupes = cv2.dilate(zone, noyau)
    n, _, stats, _ = cv2.connectedComponentsWithStats(groupes)
    blocs = []
    for i in range(1, n):
        x, y, ww, hh, _ = stats[i]
        reel = zone[y:y + hh, x:x + ww]
        encre_px = int(np.count_nonzero(reel))
        if encre_px < 40 * (dpi / 150) ** 2:  # poussière, petites taches
            continue
        ys, xs = np.nonzero(reel)
        if xs.max() - xs.min() < 2 * mm and ys.max() - ys.min() > 10 * mm:
            continue  # reste d'un trait vertical (marge), pas de l'écriture
        blocs.append(Rect(x + int(xs.min()), y + int(ys.min()), x + int(xs.max()) + 1, y + int(ys.max()) + 1))
    return blocs


def analyser_entete(rgb: np.ndarray, reglages: Reglages | None = None) -> ResultatEntete:
    """Trouve le ou les bandeaux à poser sur la page 1 d'une copie."""
    r = reglages or Reglages()
    h, w = rgb.shape[:2]
    encre = masque_encre(rgb, r.seuil_encre)
    traits = traits_horizontaux(encre, r)
    traits_ok = bool(traits) and traits[0] > h * 0.03
    if traits_ok:
        y_bas = traits[0] - int(r.dpi / 25.4 * 1.5)
    else:
        y_bas = int(h * r.hauteur_repli)
    blocs = _blocs_encre(encre, max(1, y_bas), r.dpi)

    roles: list[tuple[Rect, str]] = []
    zone_code = None
    if blocs:
        droite = max(blocs, key=lambda b: b.x1)
        for b in blocs:
            cx = (b.x0 + b.x1) / 2
            if r.garder_code and b is droite and cx > w * 0.62:
                roles.append((b, "code"))
                zone_code = b
            elif abs(cx - w / 2) < w * 0.12 and b.x0 > w * 0.30:
                roles.append((b, "titre"))
            else:
                roles.append((b, "nom"))

    a_masquer = [b for b, role in roles if role == "nom" or (role == "titre" and r.masquer_titre)]
    marge = int(r.dpi / 25.4 * r.marge_mm)
    bandeaux: list[Rect] = []
    if a_masquer:
        union = a_masquer[0]
        for b in a_masquer[1:]:
            union = union.union(b)
        bande = union.agrandi(marge)
        if traits_ok:
            bande.y1 = min(bande.y1, traits[0] - 2)
        if zone_code is not None and bande.x1 > zone_code.x0 - marge:
            bande.x1 = zone_code.x0 - marge
        bandeaux.append(bande.normalise(w, h))
    elif not traits_ok:
        # Rien trouvé : bandeau prudent sur la moitié gauche du haut de page.
        bandeaux.append(Rect(int(w * 0.02), int(h * 0.01), int(w * 0.55), y_bas))
    return ResultatEntete(bandeaux, zone_code, traits_ok, traits[0] if traits_ok else None, roles)


def a_un_entete(rgb: np.ndarray, reglages: Reglages | None = None) -> bool:
    """Vrai si la page porte les deux traits d'en-tête dans sa partie haute."""
    r = reglages or Reglages()
    encre = masque_encre(rgb, r.seuil_encre)
    traits = traits_horizontaux(encre, r)
    if len(traits) >= 2:
        return True
    # Un seul trait, mais avec de l'écriture au-dessus : on l'accepte aussi.
    return len(traits) == 1 and traits[0] > rgb.shape[0] * 0.05 and bool(_blocs_encre(encre, traits[0], r.dpi))


def position_marge_rouge(rgb: np.ndarray) -> float | None:
    """Abscisse relative (0 à 1) de la marge rouge verticale de la feuille Seyès, ou None si absente."""
    r = rgb[..., 0].astype(np.int16)
    g = rgb[..., 1].astype(np.int16)
    b = rgb[..., 2].astype(np.int16)
    rouge = (r > 150) & (r - g > 60) & (r - b > 40)
    h, w = rouge.shape
    # La feuille est rarement parfaitement droite : on cumule sur une bande de quelques colonnes.
    largeur = max(3, w // 60)
    colonnes = np.convolve(rouge.sum(axis=0), np.ones(largeur), mode="same")
    if colonnes.max() >= h * 0.4:
        return float(np.argmax(colonnes)) / w
    # Scan en niveaux de gris : la marge est le long trait vertical le plus foncé près d'un bord.
    gris = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    fonce = ((gris < 190).astype(np.uint8)) * 255
    verticales = cv2.morphologyEx(fonce, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, h // 3)))
    colonnes = np.convolve((verticales > 0).sum(axis=0), np.ones(largeur), mode="same")
    bords = np.zeros(w, bool)
    bords[: w // 4] = True
    bords[w - w // 4:] = True
    colonnes = np.where(bords, colonnes, 0)
    if colonnes.max() < h * 0.4:
        return None
    return float(np.argmax(colonnes)) / w


def orientation(rgb: np.ndarray, reglages: Reglages | None = None) -> int | None:
    """Rotation (0 ou 180) qui remet la page à l'endroit, ou None si indécidable.

    1. En-tête avec ses deux traits en haut : à l'endroit.
    2. Sinon, la marge rouge Seyès est à gauche d'une page à l'endroit.
    """
    endroit = a_un_entete(rgb, reglages)
    envers = a_un_entete(np.ascontiguousarray(rgb[::-1, ::-1]), reglages)
    if endroit and not envers:
        return 0
    if envers and not endroit:
        return 180
    x = position_marge_rouge(rgb)
    if x is not None and abs(x - 0.5) > 0.15:
        return 0 if x < 0.5 else 180
    return None
