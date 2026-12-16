"""Tests sur de fausses copies fabriquées (aucune donnée d'élève réelle)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pymupdf
import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "outils"))

import fabrique_copies  # noqa: E402
from anonymiseur import detection  # noqa: E402
from anonymiseur.export import ReglagesExport, exporter, page_masquee  # noqa: E402
from anonymiseur.lot import ReglagesLot, analyser_fichiers  # noqa: E402
from anonymiseur.modele import AUTO, A_VERIFIER, Rect  # noqa: E402

TOLERANCE = 12  # pixels : le faux scan penche légèrement la feuille


@pytest.fixture(scope="session")
def lot(tmp_path_factory):
    dossier = tmp_path_factory.mktemp("lot")
    infos = fabrique_copies.fabriquer_lot(dossier, polices=[], graine=3)
    return dossier, {i["fichier"]: i for i in infos}


@pytest.fixture(scope="session")
def copies(lot):
    dossier, _ = lot
    return analyser_fichiers(sorted(dossier.glob("*.pdf")), ReglagesLot())


def _par_source(copies, nom):
    return [c for c in copies if c.source == nom]


def _couvre(bandeaux: list[Rect], zone, tol=TOLERANCE) -> bool:
    x0, y0, x1, y1 = zone
    return any(b.x0 <= x0 + tol and b.y0 <= y0 + tol and b.x1 >= x1 - tol and b.y1 >= y1 - tol for b in bandeaux)


def _chevauche(bandeaux: list[Rect], zone, tol=TOLERANCE) -> bool:
    x0, y0, x1, y1 = zone
    return any(b.x0 < x1 - tol and b.x1 > x0 + tol and b.y0 < y1 - tol and b.y1 > y0 + tol for b in bandeaux)


@pytest.mark.parametrize("fichier", [
    "simple_01_normale.pdf",
    "simple_02_normale_retournee.pdf",
    "simple_03_nom_centre_gauche.pdf",
    "simple_04_sans_code.pdf",
    "simple_05_sans_traits.pdf",
    "double_01.pdf",
    "double_02_verso_retourne.pdf",
    "double_03_recto_retourne.pdf",
])
def test_le_nom_est_masque_et_le_code_reste_visible(lot, copies, fichier):
    _, infos = lot
    verite = infos[fichier]["verite"]
    (copie,) = _par_source(copies, fichier)
    p1 = copie.pages[0]
    for zone in verite.zones_nom:
        assert _couvre(p1.bandeaux, zone), (fichier, zone, p1.bandeaux)
    if verite.code:
        assert not _chevauche(p1.bandeaux, verite.code), (fichier, verite.code, p1.bandeaux)


def test_statuts(copies):
    statuts = {c.source: c.statut for c in copies if c.source.startswith(("simple", "double"))}
    assert statuts["simple_01_normale.pdf"] == AUTO
    assert statuts["simple_02_normale_retournee.pdf"] == AUTO
    assert statuts["double_01.pdf"] == AUTO
    # Consignes non respectées : la copie est signalée pour vérification.
    assert statuts["simple_04_sans_code.pdf"] == A_VERIFIER
    assert statuts["simple_05_sans_traits.pdf"] == A_VERIFIER


@pytest.mark.parametrize("fichier", ["double_01.pdf", "double_02_verso_retourne.pdf", "double_03_recto_retourne.pdf"])
def test_copie_double_remise_dans_l_ordre(copies, fichier):
    (copie,) = _par_source(copies, fichier)
    assert copie.double
    assert [(p.numero_source, p.moitie) for p in copie.pages] == [(1, "droite"), (2, "gauche"), (2, "droite"), (1, "gauche")]
    assert detection.a_un_entete(copie.pages[0].image)
    for p in copie.pages:
        marge = detection.position_marge_rouge(p.image)
        assert marge is not None and marge < 0.5, (fichier, p.numero_source, p.moitie)


def test_gros_pdf_decoupe_en_copies(copies):
    lot = _par_source(copies, "lot_trois_copies.pdf")
    assert [len(c.pages) for c in lot] == [2, 2, 2]


def test_page_retournee_redressee(copies):
    (copie,) = _par_source(copies, "simple_02_normale_retournee.pdf")
    assert [p.rotation for p in copie.pages] == [180, 180]


def test_export_masquage_reel(copies, tmp_path):
    choisies = copies[:3]
    crees = exporter(choisies, ReglagesExport(tmp_path, melanger=False, table_correspondance=True))
    pdfs = [c for c in crees if c.suffix == ".pdf"]
    assert len(pdfs) == 3
    assert (tmp_path / "correspondance.csv").exists()
    with pymupdf.open(pdfs[0]) as doc:
        assert doc.page_count == len(choisies[0].pages)
        assert not any(v for v in doc.metadata.values() if v and v not in ("PDF 1.7",))
        assert doc[0].get_text().strip() == ""
        assert len(doc[0].get_images()) == 1  # une seule image par page : pas d'original caché dessous
        pix = doc[0].get_pixmap(dpi=150)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3]
    b = choisies[0].pages[0].bandeaux[0]
    interieur = img[b.y0 + 4:b.y1 - 4, b.x0 + 4:b.x1 - 4]
    assert interieur.max() < 40


def test_export_un_seul_pdf(copies, tmp_path):
    crees = exporter(copies[:2], ReglagesExport(tmp_path, un_pdf_par_copie=False))
    assert len(crees) == 1
    with pymupdf.open(crees[0]) as doc:
        assert doc.page_count == sum(len(c.pages) for c in copies[:2])


def test_style_blanc(copies):
    p = copies[0].pages[0]
    img = page_masquee(p, "blanc")
    b = p.bandeaux[0]
    assert img[b.y0 + 6:b.y1 - 6, b.x0 + 6:b.x0 + 20].min() > 200


def test_rotation_manuelle_garde_le_bandeau_sur_le_nom(copies):
    p = copies[0].pages[0]
    avant = p.image[p.bandeaux[0].y0:p.bandeaux[0].y1, p.bandeaux[0].x0:p.bandeaux[0].x1].copy()
    p.tourner_180()
    b = p.bandeaux[0]
    apres = p.image[b.y0:b.y1, b.x0:b.x1]
    assert np.array_equal(avant, apres[::-1, ::-1])
    p.tourner_180()
