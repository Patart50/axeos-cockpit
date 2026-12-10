# Journal des versions

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versions [SemVer](https://semver.org/lang/fr/).

## [0.2.0] — J1 bis, Docker, raccourcis et bouton Arrêter

### Ajouté
- Bouton « ✕ Arrêter » dans l'en-tête : coupe le serveur depuis la page (confirmation, jeton exigé), puis affiche « Cockpit arrêté ».
- `--raccourci` : crée un raccourci de lancement sur le bureau (Linux : aussi dans le menu des applications ; Windows : sans fenêtre de console). Dossier `lanceurs/` : fichiers à double-cliquer pour Windows, macOS et Linux. Icône `static/icone.svg`.
- Docker : `Dockerfile` (non root, lecture seule) et `docker-compose.yml` (port publié sur 127.0.0.1, volume `axeos-data`). Options `--public-port` et `--no-shutdown`.
- CI : construction et essai de l'image Docker ; tests aussi sous Windows et macOS.

### Modifié
- `config.json` est cherché à côté du script par défaut, plus dans le dossier courant.
- Relancer le cockpit alors qu'il tourne déjà rouvre la page au lieu d'échouer.

### Corrigé
- Windows : le port est pris en usage exclusif ; sans cela, un second cockpit pouvait démarrer sur le même port (trouvé par la CI Windows).

## [0.1.0] — J1, serveur et paramétrage

### Ajouté
- Serveur local (`http.server`, bibliothèque standard) : sert la page, lit l'état de chaque mineur toutes les 5 s en parallèle, ouvre le navigateur au démarrage (`--no-browser` pour l'éviter).
- Sécurité (SPEC § 8) : écoute sur 127.0.0.1 par défaut, jeton par démarrage sur toute l'API, en-tête `Host` filtré (DNS rebinding), origine vérifiée sur les écritures, aucun CORS, CSP stricte, `config.json` en mode 600, aucun proxy système ni redirection vers les mineurs.
- Onglet Paramétrage : ajout, test, modification, ordre et retrait des mineurs (nom, IP, worker).
- Onglet Vue d'ensemble : une carte par mineur (en ligne, hashrate, shares, durée, pool principal, pool de secours et celui réellement utilisé).
- Thème clair, sombre ou automatique (thème de commun-crypto `938d1cb`, polices Public Sans et Source Serif 4 servies en local).
- Tests sur un faux mineur AxeOS, avec une réponse réelle de LV07 Pro anonymisée.

## [0.0.1] — J0, squelette

### Ajouté
- Licence AGPL-3.0.
- Spécification v0.1, journal de décisions (axeos D-001 à D-012) et passation dans `docs/`.
- Squelette `axeos_cockpit.py` (options `--host`, `--port`, `--config`, `--version`), bibliothèque standard uniquement.
- Tests pytest, ruff, CI GitHub Actions sur Python 3.10 à 3.13.
- `.github/FUNDING.yml`.
