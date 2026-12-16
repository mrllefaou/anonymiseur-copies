# Anonymiseur de copies

Petite application de bureau, en Python et **sans IA**, qui masque le nom des élèves sur des copies scannées en PDF avant la correction. Elle fonctionne sous Windows et macOS, et **rien ne quitte l'ordinateur** : aucune connexion internet, aucun service en ligne.

> Statut : conception. Aucun code n'est encore écrit. La maquette et les options sont en cours de validation.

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

## Confidentialité

Les copies scannées et les PDF produits ne doivent **jamais** être ajoutés à ce dépôt. Le fichier `.gitignore` exclut les PDF et les images.
