# Journal des versions

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versions [SemVer](https://semver.org/lang/fr/).

## [0.4.1] — Design cockpit

### Modifié
- Nouvelle identité visuelle reprise du cockpit LV07 d'origine : fond sombre quadrillé, accents néon, chiffres en chasse fixe. Thème « cockpit » par défaut, thème clair au choix.
- Chaque mineur a une carte vivante : jauge de hashrate à aiguille, anneaux de température (puce, seconde puce, régulateur), barre de puissance, ventilateur qui tourne selon sa vitesse, point « en ligne » qui pulse, « lu il y a N s » qui avance chaque seconde. Les valeurs glissent vers leur nouvelle valeur au lieu de sauter.
- La même carte, en grand, en tête de l'onglet de chaque mineur.
- Groupes de la Vue d'ensemble bordés de la couleur de l'asset (BTC orange, BCH vert, DGB cyan).
- Mouvement réduit (`prefers-reduced-motion`) : aucune animation.

### Ajouté
- Lecture du ventilateur (% et tr/min), de la fréquence, de la seconde puce, de la tension et du courant d'entrée, de la puissance maximale et du hashrate moyen.

## [0.4.0] — J3, historique et graphiques

### Ajouté
- Historique SQLite (`axeos-cockpit.db`, à côté de `config.json`, aucune dépendance) : un point par mineur et par minute pendant 30 jours, puis un point par heure pendant un an.
- Onglet de chaque mineur : graphiques du hashrate, des températures (puce et régulateur), de la puissance, de l'efficacité (J/TH) et des shares acceptées / rejetées, sur 1 h, 24 h, 7 j, 30 j ou 1 an. Changements de pool marqués en pointillés ; résumé texte et tableau des valeurs pour chaque graphique.
- Vue d'ensemble regroupée par pool réellement utilisé : mineurs en ligne, hashrate total, puissance, efficacité, shares, meilleure share, courbe du hashrate cumulé sur 24 h.
- Retirer un mineur propose d'effacer son historique.

## [0.3.0] — J2, pools et bascule

### Ajouté
- Onglet **Pools** : fiches Solo ou Partagé (nom, asset, hôte, port, compte, worker ajouté ou non, mot de passe). En solo BTC, l'adresse est vérifiée avec sa somme de contrôle (bech32, bech32m, base58) ; autres assets : avertissement. Liste avec « Utilisé par ».
- **Un onglet par mineur** : pools actuels reconnus par leur fiche, choix du pool principal et du pool de secours, aperçu exact de ce que le mineur recevra, bouton « Appliquer au mineur » (confirmation, redémarrage, suivi jusqu'à « Bascule confirmée » ou « non confirmée » après 2 min).
- Import du pool actuel d'un mineur dans la liste des pools, en un clic.
- Vue d'ensemble : nom du pool et badge Solo / Partagé, état de la bascule ; le nom d'un mineur ouvre son onglet.
- Pool de secours grisé si le firmware ne le gère pas.

## [0.2.2] — J1 quater, port du raccourci

### Corrigé
- `--raccourci` ignorait `--port` et `--config` : le raccourci les reprend maintenant (`python3 axeos_cockpit.py --raccourci --port 8033`). Utile quand le port 8090 est déjà pris par un autre logiciel.
- Windows : la réponse « corps trop grand » (413) arrivait coupée ; le corps est maintenant lu avant la réponse.

## [0.2.1] — J1 ter, raccourci Linux

### Corrigé
- Raccourci Linux qui ne faisait rien de visible : le navigateur est maintenant ouvert par `xdg-open` (puis `gio open`) avant `webbrowser`, qui pouvait ne rien trouver ou lancer un navigateur texte invisible.

### Ajouté
- `--journal` : messages et erreurs dans `axeos-cockpit.log`, à côté de `config.json`. Utilisé par les raccourcis et les lanceurs, qui n'ont pas de terminal. Toute erreur imprévue au démarrage y est écrite.
- Test de lancement « comme un raccourci » : sans terminal, sans `DISPLAY`, depuis un autre dossier, puis arrêt par la page.

**Raccourci déjà créé ?** Recréez-le avec `python3 axeos_cockpit.py --raccourci` pour qu'il passe `--journal`.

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
