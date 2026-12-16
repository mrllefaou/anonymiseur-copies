# Bibliothèques utilisées

Le code de ce dépôt est sous licence MIT (voir `LICENSE`). Les applications prêtes à l'emploi (`.exe` pour Windows, `.app` pour macOS) contiennent aussi les bibliothèques suivantes, chacune sous sa propre licence :

| Bibliothèque | Rôle | Licence |
|---|---|---|
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) / MuPDF | lecture et écriture des PDF | GNU AGPL v3 |
| [PySide6](https://doc.qt.io/qtforpython-6/) / Qt | interface | GNU LGPL v3 |
| [OpenCV](https://opencv.org/) | traitement d'image | Apache 2.0 |
| [NumPy](https://numpy.org/) | calcul sur les images | BSD 3 clauses |
| [Python](https://www.python.org/) | langage | PSF License |

Comme PyMuPDF est sous licence AGPL, les applications compilées qui l'intègrent sont distribuées dans les conditions de l'AGPL v3 : leur code source complet est celui de ce dépôt public, et chacun peut le consulter, le modifier et le redistribuer. Le code propre à l'anonymiseur reste utilisable seul sous licence MIT.
