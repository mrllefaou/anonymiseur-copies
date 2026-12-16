"""Interface de bureau (PySide6) : import du lot, vérification, bandeaux ajustables, export."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QCursor, QImage, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGraphicsItem, QGraphicsRectItem, QGraphicsScene, QGraphicsView, QGroupBox, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton, QRadioButton,
    QSpinBox, QSplitter, QToolButton, QVBoxLayout, QWidget,
)

from . import __version__
from .detection import Reglages
from .export import STYLE_BLANC, STYLE_NOIR, ReglagesExport, exporter, page_masquee
from .lot import FORMAT_AUTO, FORMAT_DOUBLE, FORMAT_SIMPLE, ReglagesLot, analyser_fichiers, resume
from .modele import A_VERIFIER, AUTO, VERIFIEE, Copie, Page, Rect

POIGNEE = 14  # taille des poignées de redimensionnement, en pixels d'écran


def vers_qimage(img: np.ndarray) -> QImage:
    h, w = img.shape[:2]
    return QImage(np.ascontiguousarray(img).data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


class Bandeau(QGraphicsRectItem):
    """Rectangle noir déplaçable et redimensionnable par ses bords et ses coins."""

    def __init__(self, rect: Rect, quand_modifie):
        super().__init__(QRectF(0, 0, rect.largeur, rect.hauteur))
        self.setPos(rect.x0, rect.y0)
        self.quand_modifie = quand_modifie
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                      | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.setBrush(QBrush(QColor(0, 0, 0, 215)))
        self.setPen(QPen(QColor(37, 99, 235), 3))
        self._bords: tuple[bool, bool, bool, bool] | None = None  # gauche, haut, droite, bas
        self._depart = QPointF()
        self._rect_depart = QRectF()

    def vers_rect(self) -> Rect:
        r = self.rect().translated(self.pos())
        return Rect(round(r.left()), round(r.top()), round(r.right()), round(r.bottom()))

    def _tolerance(self) -> float:
        vue = self.scene().views()[0] if self.scene() and self.scene().views() else None
        echelle = vue.transform().m11() if vue else 1.0
        return POIGNEE / max(echelle, 1e-3)

    def _bords_sous(self, p: QPointF) -> tuple[bool, bool, bool, bool]:
        r, t = self.rect(), self._tolerance()
        return (abs(p.x() - r.left()) < t, abs(p.y() - r.top()) < t, abs(p.x() - r.right()) < t, abs(p.y() - r.bottom()) < t)

    def hoverMoveEvent(self, e):
        g, h, d, b = self._bords_sous(e.pos())
        if (g and h) or (d and b):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif (d and h) or (g and b):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif g or d:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif h or b:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        super().hoverMoveEvent(e)

    def mousePressEvent(self, e):
        bords = self._bords_sous(e.pos())
        if any(bords) and e.button() == Qt.MouseButton.LeftButton:
            self._bords = bords
            self._depart = e.pos()
            self._rect_depart = QRectF(self.rect())
            self.setSelected(True)
            e.accept()
            return
        self._bords = None
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._bords:
            g, h, d, b = self._bords
            delta = e.pos() - self._depart
            r = QRectF(self._rect_depart)
            if g:
                r.setLeft(min(r.left() + delta.x(), r.right() - 10))
            if d:
                r.setRight(max(r.right() + delta.x(), r.left() + 10))
            if h:
                r.setTop(min(r.top() + delta.y(), r.bottom() - 10))
            if b:
                r.setBottom(max(r.bottom() + delta.y(), r.top() + 10))
            self.setRect(r)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._bords = None
        super().mouseReleaseEvent(e)
        self.quand_modifie()


class VuePage(QGraphicsView):
    """Affiche une page ; en mode tracé, un glisser crée un nouveau bandeau."""

    bandeau_trace = Signal(Rect)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setBackgroundBrush(QColor(229, 231, 235))
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.trace = False
        self._origine: QPointF | None = None
        self._apercu: QGraphicsRectItem | None = None

    def ajuster(self):
        if self.scene().items():
            self.fitInView(self.scene().itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.ajuster()

    def mousePressEvent(self, e):
        if self.trace and e.button() == Qt.MouseButton.LeftButton:
            self._origine = self.mapToScene(e.position().toPoint())
            self._apercu = self.scene().addRect(QRectF(self._origine, self._origine), QPen(QColor(37, 99, 235), 2, Qt.PenStyle.DashLine))
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._origine is not None and self._apercu is not None:
            self._apercu.setRect(QRectF(self._origine, self.mapToScene(e.position().toPoint())).normalized())
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._origine is not None and self._apercu is not None:
            r = self._apercu.rect()
            self.scene().removeItem(self._apercu)
            self._origine, self._apercu = None, None
            if r.width() > 8 and r.height() > 8:
                self.bandeau_trace.emit(Rect(round(r.left()), round(r.top()), round(r.right()), round(r.bottom())))
            return
        super().mouseReleaseEvent(e)


class Analyse(QObject):
    progression = Signal(int, int, str)
    fini = Signal(list)
    erreur = Signal(str)

    def __init__(self, fichiers: list[Path], reglages: ReglagesLot):
        super().__init__()
        self.fichiers, self.reglages = fichiers, reglages

    def lancer(self):
        try:
            copies = analyser_fichiers(self.fichiers, self.reglages, lambda i, n, f: self.progression.emit(i, n, f))
            self.fini.emit(copies)
        except Exception as exc:  # affiché à l'utilisateur plutôt que de fermer l'application
            self.erreur.emit(str(exc))


class Fenetre(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Anonymiseur de copies {__version__}  ·  tout reste sur cet ordinateur")
        self.resize(1360, 860)
        self.setAcceptDrops(True)
        self.fichiers: list[Path] = []
        self.copies: list[Copie] = []
        self.i_copie = 0
        self.i_page = 0
        self.apres = False
        self.dossier_sortie: Path | None = None
        self._fil: QThread | None = None

        separateur = QSplitter()
        separateur.addWidget(self._panneau_gauche())
        separateur.addWidget(self._panneau_centre())
        separateur.addWidget(self._panneau_droit())
        separateur.setSizes([290, 760, 310])
        self.setCentralWidget(separateur)

        self.barre = QProgressBar()
        self.barre.setMaximumWidth(260)
        self.barre.hide()
        self.statusBar().addPermanentWidget(self.barre)
        self.statusBar().showMessage("Ajoutez des PDF scannés pour commencer. Aucun fichier ne quitte cet ordinateur.")
        self._raccourcis()
        self._maj()

    # ---------- construction ----------
    def _panneau_gauche(self) -> QWidget:
        w = QWidget()
        l = QVBoxLayout(w)
        b_pdf = QPushButton("Ajouter des PDF…")
        b_pdf.clicked.connect(self.ajouter_pdf)
        b_dos = QPushButton("Ajouter un dossier…")
        b_dos.clicked.connect(self.ajouter_dossier)
        b_vider = QPushButton("Vider la liste")
        b_vider.clicked.connect(self.vider)
        indication = QLabel("Vous pouvez aussi glisser des PDF ou un dossier dans la fenêtre.")
        indication.setWordWrap(True)
        indication.setStyleSheet("color:#4b5563")
        self.lbl_fichiers = QLabel()
        self.lbl_resume = QLabel()
        self.lbl_resume.setWordWrap(True)
        self.liste = QListWidget()
        self.liste.currentRowChanged.connect(self.choisir_copie)
        self.chk_a_verifier = QCheckBox("Afficher seulement les copies à vérifier")
        self.chk_a_verifier.toggled.connect(self._remplir_liste)
        for x in (b_pdf, b_dos, indication, b_vider, self.lbl_fichiers, self.lbl_resume, self.chk_a_verifier, self.liste):
            l.addWidget(x)
        return w

    def _panneau_centre(self) -> QWidget:
        w = QWidget()
        l = QVBoxLayout(w)
        outils = QHBoxLayout()
        self.b_prec = QToolButton(text="◀")
        self.b_prec.clicked.connect(lambda: self.changer_page(-1))
        self.lbl_page = QLabel()
        self.b_suiv = QToolButton(text="▶")
        self.b_suiv.clicked.connect(lambda: self.changer_page(1))
        self.b_tracer = QPushButton("Tracer un bandeau")
        self.b_tracer.setCheckable(True)
        self.b_tracer.toggled.connect(self._mode_trace)
        self.b_suppr = QPushButton("Supprimer le bandeau")
        self.b_suppr.clicked.connect(self.supprimer_bandeau)
        self.b_tourner = QPushButton("Tourner de 180°")
        self.b_tourner.clicked.connect(self.tourner)
        self.b_apres = QPushButton("Voir le résultat")
        self.b_apres.setCheckable(True)
        self.b_apres.toggled.connect(self._basculer_apres)
        self.b_ok = QPushButton("Copie vérifiée ✓")
        self.b_ok.clicked.connect(self.marquer_verifiee)
        for x in (self.b_prec, self.lbl_page, self.b_suiv):
            outils.addWidget(x)
        outils.addStretch()
        for x in (self.b_tracer, self.b_suppr, self.b_tourner, self.b_apres, self.b_ok):
            outils.addWidget(x)
        self.lbl_remarques = QLabel()
        self.lbl_remarques.setWordWrap(True)
        self.lbl_remarques.setStyleSheet("color:#b45309")
        self.vue = VuePage()
        self.vue.bandeau_trace.connect(self.ajouter_bandeau)
        l.addLayout(outils)
        l.addWidget(self.lbl_remarques)
        l.addWidget(self.vue, 1)
        legende = QLabel("Bandeau : glissez-le pour le déplacer, tirez un bord ou un coin pour changer sa taille. "
                         "Cadre vert pointillé : code anonyme laissé visible.")
        legende.setWordWrap(True)
        legende.setStyleSheet("color:#4b5563")
        l.addWidget(legende)
        return w

    def _panneau_droit(self) -> QWidget:
        w = QWidget()
        l = QVBoxLayout(w)

        g_lot = QGroupBox("Lot scanné")
        f = QFormLayout(g_lot)
        self.cmb_format = QComboBox()
        self.cmb_format.addItem("Reconnaître automatiquement", FORMAT_AUTO)
        self.cmb_format.addItem("Copies simples (A4)", FORMAT_SIMPLE)
        self.cmb_format.addItem("Copies doubles (A3 recto verso)", FORMAT_DOUBLE)
        self.spn_pages = QSpinBox()
        self.spn_pages.setRange(0, 20)
        self.spn_pages.setSpecialValueText("selon l'en-tête")
        self.spn_pages.setToolTip("Copies simples dans un même PDF : nombre de pages par copie (0 = une copie commence à chaque en-tête)")
        f.addRow("Format", self.cmb_format)
        f.addRow("Pages par copie", self.spn_pages)
        l.addWidget(g_lot)

        g_det = QGroupBox("Repérage du nom")
        f = QFormLayout(g_det)
        self.chk_code = QCheckBox("Laisser visible le code en haut à droite")
        self.chk_code.setChecked(True)
        self.chk_titre = QCheckBox("Masquer aussi le titre centré")
        self.chk_toutes = QCheckBox("Chercher un en-tête sur toutes les pages")
        self.spn_marge = QDoubleSpinBox()
        self.spn_marge.setRange(0, 15)
        self.spn_marge.setValue(3)
        self.spn_marge.setSuffix(" mm")
        self.spn_seuil = QSpinBox()
        self.spn_seuil.setRange(60, 220)
        self.spn_seuil.setValue(135)
        self.spn_seuil.setToolTip("Plus haut : l'encre pâle est mieux vue, mais les lignes du papier aussi.")
        f.addRow(self.chk_code)
        f.addRow(self.chk_titre)
        f.addRow(self.chk_toutes)
        f.addRow("Marge du bandeau", self.spn_marge)
        f.addRow("Seuil de l'encre", self.spn_seuil)
        self.b_analyser = QPushButton("Analyser le lot")
        self.b_analyser.clicked.connect(self.analyser)
        f.addRow(self.b_analyser)
        l.addWidget(g_det)

        g_exp = QGroupBox("Export")
        v = QVBoxLayout(g_exp)
        self.rad_noir = QRadioButton("Bandeau noir plein")
        self.rad_noir.setChecked(True)
        self.rad_blanc = QRadioButton("Bandeau blanc « ANONYME »")
        grp = QButtonGroup(w)
        grp.addButton(self.rad_noir)
        grp.addButton(self.rad_blanc)
        self.rad_noir.toggled.connect(lambda _: self.afficher())
        self.rad_par_copie = QRadioButton("Un PDF par copie")
        self.rad_par_copie.setChecked(True)
        self.rad_un_pdf = QRadioButton("Un seul PDF pour tout le lot")
        grp2 = QButtonGroup(w)
        grp2.addButton(self.rad_par_copie)
        grp2.addButton(self.rad_un_pdf)
        self.chk_melanger = QCheckBox("Mélanger l'ordre des copies")
        self.chk_melanger.setChecked(True)
        self.chk_csv = QCheckBox("Table de correspondance (CSV)")
        self.chk_csv.setToolTip("Relie chaque copie anonyme au fichier scanné d'origine, pour rendre les notes. "
                                "Gardez-la sur cet ordinateur.")
        self.b_dossier = QPushButton("Choisir le dossier de sortie…")
        self.b_dossier.clicked.connect(self.choisir_dossier)
        self.lbl_dossier = QLabel("Aucun dossier choisi")
        self.lbl_dossier.setWordWrap(True)
        self.lbl_dossier.setStyleSheet("color:#4b5563")
        for x in (self.rad_noir, self.rad_blanc, self.rad_par_copie, self.rad_un_pdf, self.chk_melanger, self.chk_csv,
                  self.b_dossier, self.lbl_dossier):
            v.addWidget(x)
        l.addWidget(g_exp)
        l.addStretch()
        self.b_exporter = QPushButton("Anonymiser")
        self.b_exporter.setMinimumHeight(44)
        self.b_exporter.setStyleSheet("QPushButton{background:#1d4ed8;color:white;font-weight:600;border-radius:6px}"
                                      "QPushButton:disabled{background:#94a3b8}")
        self.b_exporter.clicked.connect(self.exporter)
        l.addWidget(self.b_exporter)
        return w

    def _raccourcis(self):
        for touche, action in ((QKeySequence.StandardKey.Delete, self.supprimer_bandeau),
                               (QKeySequence(Qt.Key.Key_Backspace), self.supprimer_bandeau),
                               (QKeySequence(Qt.Key.Key_PageDown), lambda: self.changer_copie(1)),
                               (QKeySequence(Qt.Key.Key_PageUp), lambda: self.changer_copie(-1))):
            a = QAction(self)
            a.setShortcut(touche)
            a.triggered.connect(action)
            self.addAction(a)

    # ---------- fichiers ----------
    def _ajouter(self, chemins: list[Path]):
        nouveaux = []
        for c in chemins:
            if c.is_dir():
                nouveaux += sorted(p for p in c.rglob("*") if p.suffix.lower() == ".pdf")
            elif c.suffix.lower() == ".pdf":
                nouveaux.append(c)
        for c in nouveaux:
            if c not in self.fichiers:
                self.fichiers.append(c)
        if self.dossier_sortie is None and self.fichiers:
            self.dossier_sortie = self.fichiers[0].parent / "copies anonymisées"
        self._maj()
        if nouveaux:
            self.analyser()

    def ajouter_pdf(self):
        noms, _ = QFileDialog.getOpenFileNames(self, "Choisir les copies scannées", "", "PDF (*.pdf)")
        self._ajouter([Path(n) for n in noms])

    def ajouter_dossier(self):
        d = QFileDialog.getExistingDirectory(self, "Choisir le dossier des copies scannées")
        if d:
            self._ajouter([Path(d)])

    def vider(self):
        self.fichiers, self.copies = [], []
        self._remplir_liste()
        self.afficher()
        self._maj()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self._ajouter([Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()])

    def choisir_dossier(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier où écrire les copies anonymisées")
        if d:
            self.dossier_sortie = Path(d)
            self._maj()

    # ---------- analyse ----------
    def reglages_lot(self) -> ReglagesLot:
        det = Reglages(seuil_encre=self.spn_seuil.value(), garder_code=self.chk_code.isChecked(),
                       masquer_titre=self.chk_titre.isChecked(), marge_mm=self.spn_marge.value())
        return ReglagesLot(format=self.cmb_format.currentData(), pages_par_copie=self.spn_pages.value(),
                           toutes_les_pages=self.chk_toutes.isChecked(), detection=det)

    def analyser(self):
        if not self.fichiers or self._fil is not None:
            return
        if any(c.statut == VERIFIEE for c in self.copies):
            rep = QMessageBox.question(self, "Analyser à nouveau",
                                       "Les bandeaux ajustés à la main seront remplacés. Continuer ?")
            if rep != QMessageBox.StandardButton.Yes:
                return
        self.barre.show()
        self.barre.setRange(0, len(self.fichiers))
        self._fil = QThread(self)
        self._travail = Analyse(list(self.fichiers), self.reglages_lot())
        self._travail.moveToThread(self._fil)
        self._fil.started.connect(self._travail.lancer)
        self._travail.progression.connect(self._progression)
        self._travail.fini.connect(self._analyse_finie)
        self._travail.erreur.connect(self._analyse_erreur)
        self._fil.start()
        self._maj()

    def _progression(self, i, n, fichier):
        self.barre.setValue(i)
        if fichier:
            self.statusBar().showMessage(f"Analyse de {fichier} ({i + 1}/{n})…")

    def _arreter_fil(self):
        if self._fil:
            self._fil.quit()
            self._fil.wait()
            self._fil = None
        self.barre.hide()

    def _analyse_finie(self, copies):
        self._arreter_fil()
        self.copies = copies
        self.i_copie, self.i_page = 0, 0
        self._remplir_liste()
        self.statusBar().showMessage(resume(copies))
        self._maj()

    def _analyse_erreur(self, message):
        self._arreter_fil()
        QMessageBox.warning(self, "Analyse impossible", message)
        self._maj()

    # ---------- navigation ----------
    def _indices_visibles(self) -> list[int]:
        if self.chk_a_verifier.isChecked():
            return [i for i, c in enumerate(self.copies) if c.statut == A_VERIFIER]
        return list(range(len(self.copies)))

    def _texte_copie(self, i: int) -> str:
        c = self.copies[i]
        marque = {AUTO: "auto ✓", A_VERIFIER: "à vérifier", VERIFIEE: "vérifiée ✓"}[c.statut]
        type_ = ", copie double" if c.double else ""
        return f"Copie {i + 1} — {marque}\n    {c.source}{type_}"

    def _remplir_liste(self):
        self.liste.blockSignals(True)
        self.liste.clear()
        for i in self._indices_visibles():
            it = QListWidgetItem(self._texte_copie(i))
            it.setData(Qt.ItemDataRole.UserRole, i)
            it.setToolTip(" · ".join(self.copies[i].remarques) or self.copies[i].source)
            if self.copies[i].statut == A_VERIFIER:
                it.setForeground(QColor(180, 83, 9))
            self.liste.addItem(it)
        self.liste.blockSignals(False)
        visibles = self._indices_visibles()
        if visibles:
            if self.i_copie not in visibles:
                self.i_copie = visibles[0]
            self.liste.setCurrentRow(visibles.index(self.i_copie))
        self.lbl_resume.setText(resume(self.copies) if self.copies else "")
        self.afficher()

    def choisir_copie(self, ligne: int):
        it = self.liste.item(ligne)
        if it is None:
            return
        self.i_copie = it.data(Qt.ItemDataRole.UserRole)
        self.i_page = 0
        self.afficher()

    def changer_copie(self, pas: int):
        ligne = self.liste.currentRow() + pas
        if 0 <= ligne < self.liste.count():
            self.liste.setCurrentRow(ligne)

    def changer_page(self, pas: int):
        c = self._copie()
        if c and 0 <= self.i_page + pas < len(c.pages):
            self.i_page += pas
            self.afficher()

    def _copie(self) -> Copie | None:
        return self.copies[self.i_copie] if 0 <= self.i_copie < len(self.copies) else None

    def _page(self) -> Page | None:
        c = self._copie()
        return c.pages[self.i_page] if c and self.i_page < len(c.pages) else None

    # ---------- affichage ----------
    def afficher(self):
        scene = self.vue.scene()
        scene.clear()
        p, c = self._page(), self._copie()
        if p is None or c is None:
            self.lbl_page.setText("")
            self.lbl_remarques.setText("")
            self._maj()
            return
        style = STYLE_BLANC if self.rad_blanc.isChecked() else STYLE_NOIR
        img = page_masquee(p, style) if self.apres else p.image
        scene.addPixmap(QPixmap.fromImage(vers_qimage(img)))
        if not self.apres:
            if p.zone_code:
                z = p.zone_code
                scene.addRect(QRectF(z.x0 - 6, z.y0 - 6, z.largeur + 12, z.hauteur + 12),
                              QPen(QColor(21, 128, 61), 3, Qt.PenStyle.DashLine))
            for b in p.bandeaux:
                scene.addItem(Bandeau(b, self._bandeaux_modifies))
        scene.setSceneRect(QRectF(0, 0, img.shape[1], img.shape[0]))
        self.vue.ajuster()
        moitie = f", moitié {p.moitie}" if p.moitie else ""
        self.lbl_page.setText(f" Page {self.i_page + 1} / {len(c.pages)}  ({p.source}, page {p.numero_source}{moitie}) ")
        self.lbl_remarques.setText(" · ".join(c.remarques) if c.statut == A_VERIFIER else "")
        self._maj()

    def _bandeaux_modifies(self):
        p = self._page()
        if p is None:
            return
        w, h = p.taille
        p.bandeaux = [it.vers_rect().normalise(w, h) for it in self.vue.scene().items() if isinstance(it, Bandeau)]

    def _mode_trace(self, actif: bool):
        self.vue.trace = actif
        self.vue.setCursor(QCursor(Qt.CursorShape.CrossCursor if actif else Qt.CursorShape.ArrowCursor))

    def _basculer_apres(self, actif: bool):
        self.apres = actif
        self.b_apres.setText("Retour à l'édition" if actif else "Voir le résultat")
        self.afficher()

    # ---------- actions sur la page ----------
    def ajouter_bandeau(self, r: Rect):
        p = self._page()
        if p is None:
            return
        p.bandeaux.append(r.normalise(*p.taille))
        self.b_tracer.setChecked(False)
        self.afficher()

    def supprimer_bandeau(self):
        p = self._page()
        if p is None or self.apres:
            return
        choisis = [it for it in self.vue.scene().selectedItems() if isinstance(it, Bandeau)]
        for it in choisis:
            self.vue.scene().removeItem(it)
        if choisis:
            self._bandeaux_modifies()

    def tourner(self):
        p = self._page()
        if p:
            p.tourner_180()
            self.afficher()

    def marquer_verifiee(self):
        c = self._copie()
        if c is None:
            return
        c.statut = VERIFIEE
        c.remarques.clear()
        self._remplir_liste()
        self.changer_copie(1)

    # ---------- export ----------
    def exporter(self):
        if not self.copies or self.dossier_sortie is None:
            return
        a_voir = sum(1 for c in self.copies if c.statut == A_VERIFIER)
        if a_voir:
            rep = QMessageBox.question(self, "Copies à vérifier",
                                       f"{a_voir} copie(s) n'ont pas encore été vérifiées. Anonymiser quand même ?")
            if rep != QMessageBox.StandardButton.Yes:
                return
        if self.dossier_sortie.exists() and any(self.dossier_sortie.glob("*.pdf")):
            rep = QMessageBox.question(self, "Dossier déjà rempli",
                                       f"Le dossier {self.dossier_sortie} contient déjà des PDF, "
                                       "qui peuvent être remplacés. Continuer ?")
            if rep != QMessageBox.StandardButton.Yes:
                return
        r = ReglagesExport(self.dossier_sortie, style=STYLE_BLANC if self.rad_blanc.isChecked() else STYLE_NOIR,
                           un_pdf_par_copie=self.rad_par_copie.isChecked(), melanger=self.chk_melanger.isChecked(),
                           table_correspondance=self.chk_csv.isChecked())
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            crees = exporter(self.copies, r)
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Export impossible", str(exc))
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "Terminé", f"{len(crees)} fichier(s) écrit(s) dans :\n{self.dossier_sortie}")

    def _maj(self):
        occupe = self._fil is not None
        self.lbl_fichiers.setText(f"{len(self.fichiers)} fichier(s) PDF")
        self.b_analyser.setEnabled(bool(self.fichiers) and not occupe)
        n = len(self.copies)
        self.b_exporter.setText(f"Anonymiser les {n} copies" if n else "Anonymiser")
        self.b_exporter.setEnabled(n > 0 and not occupe and self.dossier_sortie is not None)
        self.lbl_dossier.setText(str(self.dossier_sortie) if self.dossier_sortie else "Aucun dossier choisi")
        a_page = self._page() is not None
        for b in (self.b_tracer, self.b_suppr, self.b_tourner, self.b_apres, self.b_ok, self.b_prec, self.b_suiv):
            b.setEnabled(a_page)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Anonymiseur de copies")
    f = Fenetre()
    f.show()
    if len(sys.argv) > 1:
        f._ajouter([Path(a) for a in sys.argv[1:]])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
