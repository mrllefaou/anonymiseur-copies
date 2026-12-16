"""Structures de données partagées par l'analyse, l'export et l'interface."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

AUTO = "auto"
A_VERIFIER = "à vérifier"
VERIFIEE = "vérifiée"


@dataclass
class Rect:
    """Rectangle en pixels de l'image de la page : (x0, y0) en haut à gauche, (x1, y1) exclus."""
    x0: int
    y0: int
    x1: int
    y1: int

    def __post_init__(self):
        self.x0, self.y0, self.x1, self.y1 = int(self.x0), int(self.y0), int(self.x1), int(self.y1)

    def normalise(self, largeur: int, hauteur: int) -> "Rect":
        x0, x1 = sorted((self.x0, self.x1))
        y0, y1 = sorted((self.y0, self.y1))
        return Rect(max(0, x0), max(0, y0), min(largeur, x1), min(hauteur, y1))

    def agrandi(self, marge: int) -> "Rect":
        return Rect(self.x0 - marge, self.y0 - marge, self.x1 + marge, self.y1 + marge)

    @property
    def largeur(self) -> int:
        return self.x1 - self.x0

    @property
    def hauteur(self) -> int:
        return self.y1 - self.y0

    def union(self, autre: "Rect") -> "Rect":
        return Rect(min(self.x0, autre.x0), min(self.y0, autre.y0), max(self.x1, autre.x1), max(self.y1, autre.y1))


@dataclass
class Page:
    """Une page A4 d'une copie, déjà redressée."""
    image: np.ndarray  # RGB, uint8, hauteur x largeur x 3
    source: str  # nom du fichier d'origine
    numero_source: int  # numéro de la page (ou face) dans le fichier d'origine, à partir de 1
    moitie: str = ""  # "gauche" ou "droite" pour une face A3, sinon vide
    rotation: int = 0  # rotation appliquée pour la redresser (0 ou 180)
    bandeaux: list[Rect] = field(default_factory=list)
    zone_code: Rect | None = None  # zone repérée comme le code anonyme (laissée visible)
    traits_trouves: bool = False

    @property
    def taille(self) -> tuple[int, int]:
        h, w = self.image.shape[:2]
        return w, h

    def tourner_180(self) -> None:
        """Retourne la page à la main (et ses bandeaux avec)."""
        w, h = self.taille
        self.image = np.ascontiguousarray(self.image[::-1, ::-1])
        self.rotation = (self.rotation + 180) % 360
        self.bandeaux = [Rect(w - b.x1, h - b.y1, w - b.x0, h - b.y0) for b in self.bandeaux]
        if self.zone_code:
            z = self.zone_code
            self.zone_code = Rect(w - z.x1, h - z.y1, w - z.x0, h - z.y0)


@dataclass
class Copie:
    """La copie d'un élève : ses pages dans l'ordre de lecture."""
    pages: list[Page]
    source: str
    statut: str = AUTO
    remarques: list[str] = field(default_factory=list)
    double: bool = False

    def signaler(self, remarque: str) -> None:
        self.statut = A_VERIFIER
        if remarque not in self.remarques:
            self.remarques.append(remarque)
