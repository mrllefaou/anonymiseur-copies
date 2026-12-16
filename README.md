# Anonymiseur de copies

Petite application de bureau, en Python et **sans IA**, qui masque le nom des élèves sur des copies scannées en PDF avant la correction. Elle fonctionne sous Windows et macOS, et **rien ne quitte l'ordinateur** : aucune connexion internet, aucun service en ligne.

> Statut : version 0.1, développée et testée sur de **fausses copies** fabriquées par `outils/fabrique_copies.py` (aucune donnée d'élève). Les réglages seront ajustés après les premiers essais sur de vrais lots.

## Principe

- L'élève écrit à la main un code anonyme sur sa copie, par exemple `Code : A-17`. Ce code reste visible.
- L'application repère l'en-tête de la copie et pose un bandeau noir sur le nom, le prénom et la classe.
- Le traitement se fait par lot : un dossier de PDF en entrée, des PDF anonymisés en sortie.

## Repérage du nom, sans IA

L'application ne lit pas l'écriture manuscrite. Elle repère **où** se trouve le nom grâce à la présentation habituelle de la copie :

1. Les **deux traits horizontaux** tracés sous l'en-tête (place des commentaires) : tout ce qui est au-dessus forme l'en-tête.
2. Le **bloc d'encre en haut à gauche** de cet en-tête (nom, prénom, classe) est masqué. Le titre centré (« Mathématiques, devoir 1 ») peut rester visible.
3. La zone **« Code : … »** est laissée visible, ou une case fixe réglable.
4. Si les traits ne sont pas trouvés : bande masquée en haut de page, et la copie est marquée **« à vérifier »**.

Le bandeau peut toujours être déplacé, redimensionné ou tracé à la main dans l'aperçu.

## Copies doubles (A3) et copies simples

- Recto A3 : moitié droite = page 1, moitié gauche = page 4. Verso : moitié gauche = page 2, moitié droite = page 3.
- Chaque face A3 est coupée en deux et les pages sont remises dans l'ordre 1, 2, 3, 4. Le recto est reconnu grâce à l'en-tête, et une face scannée à l'envers est redressée.
- Une face A4 est traitée comme une copie simple. Lots mélangés possibles, lots séparés conseillés au début.

## Options prévues

- Bandeau noir plein, ou blanc avec « ANONYME ».
- Première page seulement, ou toutes les pages.
- Un PDF par copie (`copie-001.pdf`, …) ou un seul PDF pour le lot.
- Ordre des copies mélangé à l'export.
- Table de correspondance fichier d'origine ↔ copie anonyme, en CSV local, pour rendre les notes.
- Masquage réel : les pixels du nom sont effacés dans le PDF, pas seulement recouverts.

## Étapes du projet

1. Validation de la maquette et des options.
2. Dépôt GitHub (ce dépôt).
3. Prototype de détection testé sur de vraies copies scannées.
4. Interface : import du lot, aperçu, bandeau ajustable, export.
5. Masquage définitif dans les PDF.
6. Paquets à installer : `.exe` pour Windows, `.app` pour macOS.
7. Essai sur un vrai devoir, puis corrections.

## Outils envisagés

Python 3.12, PySide6 (interface Qt), PyMuPDF (lecture et masquage des PDF), OpenCV (repérage des traits et de l'encre), PyInstaller (paquets Windows et macOS).

## Installer et lancer

### Version prête à l'emploi
Téléchargez la dernière version dans **[Releases](../../releases/latest)** :
- `anonymiseur-copies-Windows` : un `.exe` à double-cliquer. Au premier lancement, Windows peut afficher « Windows a protégé votre ordinateur » : *Informations complémentaires* puis *Exécuter quand même*.
- `anonymiseur-copies-macOS` : une application `.app`. Au premier lancement : clic droit sur l'application, *Ouvrir*, puis *Ouvrir* (l'application n'est pas signée par Apple).

Pour publier une nouvelle version : *Releases* › *Draft a new release*, un tag au choix (par exemple `v0.2.0`), *Publish release*. Une dizaine de minutes plus tard, GitHub y ajoute automatiquement les zip Windows et macOS. Ces fichiers ne sont pas dans le code source : c'est voulu, ils sont trop lourds pour le dépôt.

### Depuis le code source
Python 3.10 ou plus récent doit être installé. Clonez le dépôt dans le dossier de votre choix, puis double-cliquez sur `Lancer (Windows).bat` ou `Lancer (Mac).command`. Le premier lancement installe les bibliothèques dans un dossier `.venv`, les suivants sont immédiats.

À la main :
```
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows : .venv\Scripts\pip
.venv/bin/python lancer.py
```

## Utilisation

1. **Ajouter** les PDF scannés (bouton ou glisser-déposer d'un dossier). L'analyse démarre seule.
2. **Vérifier** : la liste à gauche indique « auto ✓ » ou « à vérifier », avec la raison. Le bandeau se déplace à la souris et se redimensionne par ses bords et ses coins. « Tracer un bandeau » en ajoute un, la touche Suppr enlève celui qui est sélectionné, « Tourner de 180° » redresse une page.
3. **Voir le résultat** montre la page telle qu'elle sera exportée.
4. **Anonymiser** : choisir le dossier de sortie, puis exporter.

Un gros PDF contenant plusieurs copies simples est découpé automatiquement : une nouvelle copie commence à chaque page qui porte un en-tête (ou tous les N pages, réglable).

## Développement

```
pip install -r requirements-dev.txt
python outils/fabrique_copies.py /tmp/lot          # fabrique un lot de fausses copies
python -m pytest -q                                # tests sur ces fausses copies
```

Organisation du code :
- `anonymiseur/detection.py` : encre, traits d'en-tête, blocs nom / titre / code, sens de la page ;
- `anonymiseur/lot.py` : lecture des PDF, copies simples et doubles, ordre des pages ;
- `anonymiseur/export.py` : masquage dans les pixels et écriture des PDF ;
- `anonymiseur/app.py` : interface PySide6.

## Confidentialité

Les copies scannées et les PDF produits ne doivent **jamais** être ajoutés à ce dépôt. Le fichier `.gitignore` exclut les PDF et les images.

## Licence, avertissement

- **Licence MIT** (fichier `LICENSE`) : chacun peut utiliser, copier, modifier et redistribuer ce code librement, y compris pour un autre usage, à condition de garder la mention de licence. Les bibliothèques intégrées aux applications prêtes à l'emploi ont leurs propres licences : voir `TIERS.md`.
- **Développé avec l'aide d'une IA** (Claude, d'Anthropic), à partir d'un cahier des charges d'enseignant, et testé sur de fausses copies.
- **Fourni tel quel, sans aucune garantie.** L'application ne lit pas l'écriture : elle repère des zones. Vérifiez toujours les copies anonymisées avant de les transmettre, en particulier celles marquées « à vérifier ». L'utilisateur reste responsable du traitement des données de ses élèves.
