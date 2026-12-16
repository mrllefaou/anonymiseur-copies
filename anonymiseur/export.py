"""Export des copies anonymisées.

Le masquage est réel : le bandeau est peint dans les pixels de l'image, puis le PDF
est reconstruit à partir de ces images. Il ne reste dans le fichier ni texte caché,
ni calque, ni image d'origine sous le bandeau, ni métadonnées du scan.
"""
from __future__ import annotations

import csv
import io
import random
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from .modele import Copie, Page

A4_POINTS = (595.28, 841.89)

STYLE_NOIR = "noir"
STYLE_BLANC = "blanc"


@dataclass
class ReglagesExport:
    dossier: Path
    style: str = STYLE_NOIR
    un_pdf_par_copie: bool = True
    melanger: bool = True
    table_correspondance: bool = False
    qualite_jpeg: int = 80
    prefixe: str = "copie"


def page_masquee(page: Page, style: str = STYLE_NOIR) -> np.ndarray:
    """Image de la page avec les bandeaux peints dans les pixels."""
    img = page.image.copy()
    w, h = page.taille
    for b in page.bandeaux:
        b = b.normalise(w, h)
        if b.largeur <= 0 or b.hauteur <= 0:
            continue
        if style == STYLE_BLANC:
            img[b.y0:b.y1, b.x0:b.x1] = 255
            cv2.rectangle(img, (b.x0, b.y0), (b.x1 - 1, b.y1 - 1), (90, 90, 90), 2)
            taille = max(0.4, min(b.hauteur / 60, b.largeur / 260))
            (tw, th), _ = cv2.getTextSize("ANONYME", cv2.FONT_HERSHEY_SIMPLEX, taille, 2)
            cv2.putText(img, "ANONYME", (b.x0 + (b.largeur - tw) // 2, b.y0 + (b.hauteur + th) // 2),
                        cv2.FONT_HERSHEY_SIMPLEX, taille, (90, 90, 90), 2, cv2.LINE_AA)
        else:
            img[b.y0:b.y1, b.x0:b.x1] = 0
    return img


def _jpeg(img: np.ndarray, qualite: int) -> bytes:
    ok, data = cv2.imencode(".jpg", cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, qualite])
    if not ok:
        raise RuntimeError("encodage JPEG impossible")
    return data.tobytes()


def _ajouter_page(doc: pymupdf.Document, img: np.ndarray, qualite: int) -> None:
    h, w = img.shape[:2]
    largeur, hauteur = A4_POINTS if h >= w else A4_POINTS[::-1]
    page = doc.new_page(width=largeur, height=hauteur)
    page.insert_image(page.rect, stream=io.BytesIO(_jpeg(img, qualite)).getvalue(), keep_proportion=True)


def _enregistrer(doc: pymupdf.Document, chemin: Path) -> None:
    doc.set_metadata({})
    doc.save(chemin, garbage=4, deflate=True)


def exporter(copies: list[Copie], r: ReglagesExport) -> list[Path]:
    """Écrit les PDF anonymisés et renvoie la liste des fichiers créés."""
    r.dossier.mkdir(parents=True, exist_ok=True)
    ordre = list(range(len(copies)))
    if r.melanger:
        random.SystemRandom().shuffle(ordre)
    largeur_num = max(3, len(str(len(copies))))
    crees: list[Path] = []
    correspondance = []
    lot = pymupdf.open() if not r.un_pdf_par_copie else None
    for rang, i in enumerate(ordre, 1):
        copie = copies[i]
        nom = f"{r.prefixe}-{rang:0{largeur_num}d}"
        doc = lot if lot is not None else pymupdf.open()
        premiere = doc.page_count + 1
        for page in copie.pages:
            _ajouter_page(doc, page_masquee(page, r.style), r.qualite_jpeg)
        if lot is None:
            chemin = r.dossier / f"{nom}.pdf"
            _enregistrer(doc, chemin)
            doc.close()
            crees.append(chemin)
            cible = chemin.name
        else:
            cible = f"pages {premiere} à {doc.page_count}"
        pages_source = ", ".join(f"{p.numero_source}{' ' + p.moitie if p.moitie else ''}" for p in copie.pages)
        correspondance.append((nom, cible, copie.source, pages_source))
    if lot is not None:
        chemin = r.dossier / f"{r.prefixe}s-anonymisees.pdf"
        _enregistrer(lot, chemin)
        lot.close()
        crees.append(chemin)
    if r.table_correspondance:
        chemin = r.dossier / "correspondance.csv"
        with open(chemin, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["copie anonyme", "fichier ou pages", "fichier scanné d'origine", "pages d'origine"])
            w.writerows(correspondance)
        crees.append(chemin)
    return crees
