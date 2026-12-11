# Journal des versions

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versions [SemVer](https://semver.org/lang/fr/).

## [1.0.0] — Première version stable

### Ajouté
- README réécrit pour la v1 : fonctions, principes, limites, guide F12 pour les stats de pool, tableau « Testé sur », captures faites sur des mineurs simulés (`docs/captures/`).
- Import de pools : une fiche avec une URL de stats est signalée (son site sera lu sur Internet), comme pour une saisie (D-030).

### Corrigé
- QR code de don Bitcoin : il contient l'adresse seule au lieu de l'URI `bitcoin:…`, que des wallets lisaient puis refusaient (D-039, commun D-012).

### Modifié
- SPEC passée en v1.0 : objet, écrans, sécurité et interface décrivent ce qui est livré (D-038).

## [0.7.0] — Bascule groupée, import/export des pools, À propos et soutien

### Ajouté
- **Bascule groupée** (Vue d'ensemble, SPEC § 7, D-037) : cocher plusieurs mineurs, choisir un pool principal et un secours ; chaque mineur reçoit sa config avec son propre worker puis redémarre, l'un après l'autre. Résultat par mineur ; un mineur hors ligne ou sans secours est signalé sans bloquer les autres. API : `POST /api/apply-group`.
- **Import / export des pools** (onglet Pools) : fichier JSON `axeos-cockpit-pools-AAAA-MM-JJ.json`, sans identifiants internes ; à l'import, chaque fiche est revalidée et les doublons (même hôte, port et compte) sont ignorés. L'export contient les comptes et mots de passe des pools : l'interface le signale. API : `GET /api/pools/export`, `POST /api/pools/import`.
- **Onglet « À propos »** : ce que fait le cockpit, confidentialité, limites, et section **Auteur et soutien** (GitHub Sponsors, adresses de don Bitcoin et EVM avec QR codes générés dans la page, bouton de copie). Le lien « Soutenir le projet » du pied de page y mène.
- Modèle d'issue **« Nouveau format de stats de pool »** (guide F12, exemple JSON anonymisé).
- CI : job `soutien` qui compare les adresses de don au dernier tag de commun-crypto.

### Modifié
- Carte d'un mineur hors ligne : désaturée et bordure en tirets au lieu d'être transparente (le texte gardait un contraste insuffisant).

## [0.6.1] — Stats du site du pool, accès direct aux mineurs

### Ajouté
- **Stats du site du pool** (SPEC § 16, D-029, D-030) : dans la fiche d'un pool, un format (CKPool, Public-Pool, Miningcore, Offchain ou « Autre, affichage brut ») et une URL (`{address}` remplacé par le compte), avec un guide F12. Lues par le serveur toutes les 60 s au plus, uniquement pour les pools qui ont une URL. Le bloc du pool affiche alors la source (« Direct » ou « Cache 60s », « Erreur pool »), le hashrate 1 h / 24 h et le record du pool, la dernière share, les workers et les valeurs propres au format (solde, payé, shares…).
- **Pool partagé au prorata (Offchain)** : fenêtre de comptage avec compte à rebours, part du travail cumulé et sats projetés, rang, seuil de paiement, probabilité de bloc d'ici la fin et espérance.
- Vue d'ensemble : bouton **« Ouvrir ↗ »** sur la carte de chaque mineur, qui mène à son onglet.

### Modifié
- Vue d'ensemble : l'historique global passe en bas de la page.

## [0.6.0] — Page du cockpit d'origine : direct, visualiseur, pool, rentabilité, blocs

### Ajouté
- **Flux en direct de chaque mineur** : le cockpit lit le flux de logs AxeOS (`ws://mineur/api/ws`, comme l'interface AxeOS ; client WebSocket de la bibliothèque standard) et en tire les résolutions ASIC, les shares envoyées, les réponses de la pool (latence, motif de rejet), le job `mining.notify`, la difficulté réseau et le vardiff. Reconnexion automatique (5 s → 60 s).
- Onglet d'un mineur, mise en page du cockpit d'origine, dans l'ordre : bandeau (nom, 🏆 **best ever**, best session, pool, worker, secours, état du flux, **⚙ Configurer**, Pause) ; les quatre cartes (compteurs clés : shares et taux, best diff session, **latence stratum**, **cible vardiff**) ; bandeau `mining.notify` ; **visualiseur des résolutions ASIC** (barres qui montent à chaque résolution, 90 s, échelle log, seuil vardiff, survol détaillé, toast « share envoyée ») avec ses compteurs et les tableaux « Dernières diffs faites » / « Shares envoyées à la pool » ; bloc du pool (meilleure share 24 h, difficulté réseau, best ever, hashrate 1 h / 24 h, dernière share, meilleure share par heure, rejets par motif) ; **Rentabilité & espérance** (gains, coût électrique, résultat, espérance de bloc, projection par jour ; détail en accordéon) ; **Blocs trouvés** ; **console des logs** (filtres Tous / Shares / Stratum / Power) ; historique en bas.
- **Configuration en fenêtre** (bouton ⚙ du bandeau) : pools actuels, changement de pool, accès à la fiche du mineur.
- **Menu du clic droit** : basculer sur un pool, configurer, copier la config stratum, rafraîchir, remettre les résolutions à zéro, vider la console, pause. Maj + clic droit : menu du navigateur.
- **Cumul** : sous-onglets Σ Parc / par asset / par pool, chacun avec la même page additionnée (une couleur par mineur dans le visualiseur, un anneau de température par mineur, latence moyenne, vardiff).
- Vue d'ensemble : **historique global du parc** (hashrate et puissance cumulés, 1 h à 1 an).
- Fiche de pool : récompense d'un bloc et identifiant de cours CoinPaprika (facultatifs). Réglage « Cours en ligne », **désactivé par défaut** : aucun appel internet sans accord.
- API : `/api/live`, `/api/poolstats`, `/api/economics`, `/api/blocks` (portée `miner=`, `pool=`, `coin=` ou `all=1`). Shares, records et blocs enregistrés dans la base SQLite.

### Modifié
- Montants en `Decimal` arrondis lisiblement (0,01 € au-delà de 1 €, 0,0001 € au-delà de 1 centime).

## [0.5.0] — Cockpit d'origine, cumul et consommation électrique

### Ajouté
- Onglet **Cumul** : puissance et données additionnées pour tout le parc, **par asset** (plusieurs pools d'un même coin s'additionnent) et **par pool** réellement utilisé. Par cumul : mineurs en ligne, hashrate, puissance, efficacité, shares, meilleure share, énergie et coût sur 24 h, 7 j ou 30 j, part du hashrate du parc, courbe du hashrate cumulé (et de la puissance pour tout le parc).
- Vue d'ensemble : panneau **Consommation électrique** — puissance totale, énergie et coût sur 24 h, projection par jour et sur 30 jours, puis une ligne par mineur (puissance, part du total, efficacité, énergie, coût).
- Paramétrage : **prix du kWh** (€), enregistré dans `config.json`, en `Decimal` (SPEC § 18). Vide : énergie seule, sans coût.
- API : `GET /api/energy?period=24h|7d|30d|1y`, `PUT /api/settings`, `GET /api/history?coin=…` et `?all=1`.

### Modifié
- Mise en page du cockpit d'origine : en-tête en carte (onglets dedans, résumé du parc en chasse fixe), et dans l'onglet d'un mineur quatre cartes d'instruments — hashrate temps réel, températures matériel (légende < 62 / 62–68 / > 68 °C), énergie et refroidissement (tension, courant, ventilateur), compteurs clés (shares et taux de succès, meilleure share et record, tension cœur, puces ASIC). Libellés en capitales, page plus large (1 480 px).
- Vue d'ensemble : chaque groupe de pool garde un bandeau court (en ligne, hashrate, puissance) ; le détail du cumul et sa courbe passent dans l'onglet Cumul (D-035).
- Les cumuls (parc, asset, pool) ne comptent que les mineurs encore déclarés.
- Courbes : voile sous la première courbe ; un axe constant à 0 n'affiche plus « -0 ».
- Téléphone : plus de débordement horizontal dans l'onglet Pools.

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
