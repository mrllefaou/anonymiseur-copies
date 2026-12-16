"""Lecture des PDF scannés et découpage en copies : copies simples (A4) et copies doubles (A3)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import numpy as np
import pymupdf

from . import detection
from .detection import Reglages
from .modele import A_VERIFIER, Copie, Page

FORMAT_AUTO = "auto"
FORMAT_SIMPLE = "simple"
FORMAT_DOUBLE = "double"


@dataclass
class ReglagesLot:
    format: str = FORMAT_AUTO  # auto : une face paysage est une copie double, une face portrait une copie simple
    pages_par_copie: int = 0  # 0 : une nouvelle copie commence à chaque page qui porte un en-tête
    toutes_les_pages: bool = False  # chercher un en-tête à masquer sur toutes les pages
    detection: Reglages = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.detection is None:
            self.detection = Reglages()


def lire_pdf(chemin: Path, dpi: int) -> list[np.ndarray]:
    """Rend chaque page du PDF en image RGB."""
    images = []
    with pymupdf.open(chemin) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
            images.append(img.copy())
    return images


def _tourner(img: np.ndarray, angle: int) -> np.ndarray:
    return np.ascontiguousarray(img[::-1, ::-1]) if angle == 180 else img


def _est_paysage(img: np.ndarray) -> bool:
    h, w = img.shape[:2]
    return w > h * 1.15


def _moities(face: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    w = face.shape[1]
    return np.ascontiguousarray(face[:, : w // 2]), np.ascontiguousarray(face[:, w // 2:])


def _orientation_recto(face: np.ndarray, r: Reglages) -> int | None:
    """Pour une face A3 : 0 ou 180 si sa moitié droite (une fois redressée) porte l'en-tête de la page 1."""
    for angle in (0, 180):
        _, droite = _moities(_tourner(face, angle))
        if detection.a_un_entete(droite, r):
            return angle
    return None


def _orientation_face(face: np.ndarray, r: Reglages) -> int | None:
    """Pour une face A3 sans en-tête : vote de la marge rouge des deux moitiés."""
    votes = [detection.orientation(m, r) for m in _moities(face)]
    votes = [v for v in votes if v is not None]
    if votes and all(v == votes[0] for v in votes):
        return votes[0]
    return None


def copies_doubles(faces: list[np.ndarray], source: str, numeros: list[int], r: Reglages) -> list[Copie]:
    """Regroupe les faces A3 deux par deux (recto, verso) et remet les pages dans l'ordre 1, 2, 3, 4.

    Recto : moitié droite = page 1, moitié gauche = page 4.
    Verso : moitié gauche = page 2, moitié droite = page 3.
    """
    copies = []
    for k in range(0, len(faces), 2):
        paire = list(zip(faces[k:k + 2], numeros[k:k + 2]))
        remarques = []
        orient = [_orientation_recto(f, r) for f, _ in paire]
        if len(paire) == 2 and orient[0] is None and orient[1] is not None:
            paire.reverse()
            orient.reverse()
        rot_recto = orient[0]
        if rot_recto is None:
            remarques.append("en-tête introuvable sur la copie double : recto supposé être la première face")
            rot_recto = _orientation_face(paire[0][0], r) or 0
        recto, n_recto = paire[0]
        recto = _tourner(recto, rot_recto)
        gauche_r, droite_r = _moities(recto)
        p1 = Page(droite_r, source, n_recto, "droite", rot_recto)
        p4 = Page(gauche_r, source, n_recto, "gauche", rot_recto)
        pages = [p1]
        if len(paire) == 2:
            verso, n_verso = paire[1]
            rot_verso = _orientation_face(verso, r)
            if rot_verso is None:
                rot_verso = rot_recto
            verso = _tourner(verso, rot_verso)
            gauche_v, droite_v = _moities(verso)
            pages += [Page(gauche_v, source, n_verso, "gauche", rot_verso),
                      Page(droite_v, source, n_verso, "droite", rot_verso)]
        else:
            remarques.append("face A3 seule : pas de verso trouvé")
        pages.append(p4)
        c = Copie(pages, source, double=True)
        for m in remarques:
            c.signaler(m)
        copies.append(c)
    return copies


def copies_simples(images: list[np.ndarray], source: str, numeros: list[int], rl: ReglagesLot) -> list[Copie]:
    """Redresse chaque page A4 puis découpe le fichier en copies."""
    r = rl.detection
    pages = []
    entetes = []
    precedent: int | None = None
    for img, n in zip(images, numeros):
        angle = detection.orientation(img, r)
        incertain = angle is None
        if angle is None and precedent is not None:
            # Les pages d'un même scan passent en général dans le même sens.
            angle, incertain = precedent, False
        precedent = angle if angle is not None else precedent
        img = _tourner(img, angle or 0)
        p = Page(img, source, n, "", angle or 0)
        pages.append((p, incertain))
        entetes.append(detection.a_un_entete(img, r))

    copies: list[Copie] = []
    for i, ((p, incertain), entete) in enumerate(zip(pages, entetes)):
        if rl.pages_par_copie > 0:
            nouvelle = i % rl.pages_par_copie == 0
        else:
            nouvelle = i == 0 or entete
        if nouvelle:
            copies.append(Copie([p], source))
        else:
            copies[-1].pages.append(p)
        if incertain:
            copies[-1].signaler(f"sens de la page {n_lisible(p)} incertain")
    return copies


def n_lisible(p: Page) -> str:
    return f"{p.numero_source}{' ' + p.moitie if p.moitie else ''}"


def placer_bandeaux(copie: Copie, rl: ReglagesLot) -> None:
    """Pose les bandeaux détectés sur la page 1 (et les suivantes si demandé)."""
    cibles = copie.pages if rl.toutes_les_pages else copie.pages[:1]
    for i, page in enumerate(cibles):
        if i > 0 and not detection.a_un_entete(page.image, rl.detection):
            continue
        res = detection.analyser_entete(page.image, rl.detection)
        page.bandeaux = res.bandeaux
        page.zone_code = res.zone_code
        page.traits_trouves = res.traits_trouves
        if i == 0:
            if not res.traits_trouves:
                copie.signaler("les deux traits sous l'en-tête n'ont pas été trouvés")
            if not res.bandeaux:
                copie.signaler("aucune écriture trouvée à masquer dans l'en-tête")
            if rl.detection.garder_code and res.zone_code is None:
                copie.signaler("pas de code repéré en haut à droite")


def analyser_fichiers(chemins: Iterable[Path], rl: ReglagesLot,
                      progression: Callable[[int, int, str], None] | None = None) -> list[Copie]:
    chemins = list(chemins)
    toutes: list[Copie] = []
    for k, chemin in enumerate(chemins):
        if progression:
            progression(k, len(chemins), chemin.name)
        images = lire_pdf(chemin, rl.detection.dpi)
        numeros = list(range(1, len(images) + 1))
        if rl.format == FORMAT_DOUBLE:
            doubles = [True] * len(images)
        elif rl.format == FORMAT_SIMPLE:
            doubles = [False] * len(images)
        else:
            doubles = [_est_paysage(i) for i in images]
        # Découpe le fichier en suites de faces de même type.
        i = 0
        while i < len(images):
            j = i
            while j < len(images) and doubles[j] == doubles[i]:
                j += 1
            if doubles[i]:
                copies = copies_doubles(images[i:j], chemin.name, numeros[i:j], rl.detection)
            else:
                copies = copies_simples(images[i:j], chemin.name, numeros[i:j], rl)
            for c in copies:
                placer_bandeaux(c, rl)
            toutes += copies
            i = j
    if progression:
        progression(len(chemins), len(chemins), "")
    return toutes


def resume(copies: list[Copie]) -> str:
    a_voir = sum(1 for c in copies if c.statut == A_VERIFIER)
    return f"{len(copies)} copies, {len(copies) - a_voir} détectées automatiquement, {a_voir} à vérifier"
