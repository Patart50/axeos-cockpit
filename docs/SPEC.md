# axeos-cockpit — Spécification v1.0

État au 11 déc. 2026 : v1.0.0 en PR (J0 à J8 livrés, § 1 à § 19), tag à poser par Arnaud. Un seul poste (axeos D-019). Décisions confirmées le 10 déc. 2026 (axeos D-032).

## 1. Objet

Interface locale pour **gérer et surveiller plusieurs mineurs AxeOS** (Bitaxe, NerdQaxe, LuckyMiner, et tout firmware dérivé d'ESP-Miner) depuis une seule page : sur quel pool est chaque mineur, bascule en un clic (seul ou en groupe), pool de secours, instruments en direct, historique, stats de pool, blocs trouvés et rentabilité.

Version publique d'un cockpit privé pour LuckyMiner LV07 Pro, dont elle reprend le design et la page (axeos D-034, D-036), réécrite sans aucune donnée réelle (axeos D-005).

Hors périmètre v1 (axeos D-025, D-036) : nœud RPC (un « bloc » n'est donc pas vérifié sur la chaîne), merged mining, réglages matériels (fréquence, tension, ventilateur), accès depuis un autre poste du réseau (axeos D-019).

## 2. Utilisateurs

Mineur particulier avec 1 à 20 machines AxeOS sur son réseau local. Sait trouver l'IP de son mineur et lancer une commande Python. Pas forcément développeur.

## 3. Fonctionnement général

- Un seul fichier Python (`axeos_cockpit.py`), **bibliothèque standard uniquement**, Python 3.10+ (axeos D-002).
- `python3 axeos_cockpit.py` → serveur sur `http://127.0.0.1:8090/`, la page s'ouvre dans le navigateur.
- Le serveur sert la page (HTML, CSS, JS sans build) et relaie les appels vers les mineurs déclarés, **et seulement eux** (axeos D-006).
- Configuration dans `config.json` à côté du script (ou `--config <chemin>`), jamais versionné (axeos D-018).
- Lancement par raccourci (`--raccourci`, ou fichiers de `lanceurs/`) et arrêt par le bouton « ✕ Arrêter » de la page (axeos D-017). Relancer un cockpit déjà ouvert rouvre la page.
- Variante Docker : image non root en lecture seule, port publié sur 127.0.0.1, configuration dans le volume `/data`, pas de bouton « Arrêter » (axeos D-016).
- Aucune télémétrie, aucun CDN. Appels vers Internet seulement à la demande de l'utilisateur et signalés : stats d'un pool dont l'URL est saisie ou importée, cours si « Cours en ligne » est coché (désactivé par défaut) (axeos D-030, D-037).

## 4. Écrans (onglets)

1. **Paramétrage** — affiché d'office au premier lancement (aucun mineur déclaré).
   - Ajouter un mineur : nom, adresse IP (ou nom d'hôte local), nom de worker.
   - Bouton « Tester » : lit `/api/system/info` (axeos D-013), affiche modèle (`minerModel` ou `deviceModel`, `ASICModel`, `boardVersion`), version du firmware, hashrate, pool actuel et pool de secours. Le mineur n'est enregistré qu'après un test réussi ou une confirmation explicite.
   - Proposer d'importer le pool actuel du mineur dans la liste des pools s'il n'y est pas.
   - Modifier, supprimer, réordonner les mineurs.
   - Prix du kWh (§ 18). « Cours en ligne » se coche dans le bloc Rentabilité.
2. **Vue d'ensemble** — panneau de consommation électrique (parc et mineur par mineur, § 15), bascule groupée, puis une carte vivante par mineur, **regroupées par pool réellement utilisé** (axeos D-028 ; « Pool inconnu » sinon), et l'historique global du parc en bas.
3. **Cumul** — la page d'un mineur additionnée, en sous-onglets parc / asset / pool (§ 15, axeos D-035, D-036).
4. **Un onglet par mineur** — page du cockpit d'origine (§ 19, axeos D-036) ; configuration (pool principal et secours, « Appliquer » avec confirmation, redémarrage et suivi) dans une fenêtre ouverte par ⚙ ou par le clic droit.
5. **Pools** — liste, ajout, modification, suppression, stats du site du pool (§ 16), import et export JSON.
6. **À propos et limites** — ce que fait le cockpit, confidentialité, limites, section « Auteur et soutien » (axeos D-011, D-037).

Bascule groupée (axeos D-037) : depuis la vue d'ensemble, appliquer un même pool principal (et un secours) à plusieurs mineurs cochés ; une bascule par mineur selon § 7, l'une après l'autre, un résultat par mineur, un échec n'arrête pas les suivantes.

Import / export des pools (axeos D-037) : fichier JSON `axeos-cockpit/pools` version 1, sans identifiant interne. À l'import, chaque fiche est revalidée comme une saisie, les doublons (hôte + port + compte) sont ignorés, une fiche avec URL de stats est signalée (appel Internet). L'export contient comptes et mots de passe stratum : averti dans l'interface.

## 5. Pools : solo et partagé

Champs d'une fiche : nom, asset (symbole, ex. BTC, BCH, DGB), **type** (`solo` ou `partage`), hôte, port, compte, mot de passe (défaut `x`), worker ajouté automatiquement (oui / non).

Ce que change le type (axeos D-008) :

| | Solo | Partagé |
|---|---|---|
| Compte | adresse de paiement de l'asset, obligatoire | identifiant du compte sur le pool ou adresse, selon le pool |
| Contrôle à la saisie | format d'adresse vérifié pour BTC (bech32 / base58 avec somme de contrôle) ; autre asset : avertissement si ça ne ressemble pas à une adresse | aucun contrôle de format |
| Badge | « Solo » : le bloc entier revient au mineur qui le trouve, sinon rien | « Partagé » : gains réguliers au prorata, selon les règles du pool |
| Texte d'aide | rappel : l'espérance de bloc d'un petit mineur se compte en années ou siècles | rappel : vérifier le seuil de paiement et les frais du pool |

Utilisateur stratum envoyé au mineur : `<compte>.<worker du mineur>` si « worker ajouté » est coché, sinon `<compte>` tel quel (axeos D-009). Un même pool sert donc à plusieurs mineurs sans dupliquer la fiche.

Pas de préréglages de pools publics en v1 (axeos D-012) ; l'import du pool actuel d'un mineur sert de départ.

## 6. Pool de secours

AxeOS expose `fallbackStratumURL`, `fallbackStratumPort`, `fallbackStratumUser` en lecture, et accepte `fallbackStratumPassword` en écriture (axeos D-010) ; les mots de passe ne sont jamais relus (axeos D-014). Si un mineur ne renvoie pas ces champs, le choix du secours est grisé pour ce mineur avec la mention « firmware sans pool de secours ». L'indicateur « sur le secours » vient de `isUsingFallbackStratum` quand il existe.

## 7. Détection et bascule

- Détection : hôte (minuscules, sans `stratum+tcp://`), port, puis utilisateur stratum comparés aux fiches. Deux fiches identiques (hôte + port + compte) sont refusées.
- Bascule : `PATCH /api/system` avec les champs principal et secours, puis `POST /api/system/restart`. Suivi jusqu'à 120 s : « Redémarrage… » puis « Confirmé » quand `/api/system/info` renvoie la nouvelle config, sinon « Non confirmé, vérifier dans AxeOS ».
- Lecture d'état : toutes les 5 s par mineur, côté serveur, en parallèle (un fil par mineur), délai 4 s.

## 8. Sécurité

Le serveur peut reconfigurer des mineurs : une page web malveillante ouverte dans le même navigateur ne doit pas pouvoir rediriger le hashrate vers une autre adresse (axeos D-007).

- Écoute sur `127.0.0.1` par défaut ; `--host 0.0.0.0` possible avec avertissement au démarrage.
- Toute requête de l'API (lecture comprise) exige un jeton aléatoire généré au démarrage, injecté dans la page, envoyé en en-tête `X-Cockpit-Token` ; refus sinon.
- En-tête `Host` vérifié (localhost ou IP littérale sur le port du serveur : protection contre le DNS rebinding) ; `Origin` vérifié sur les écritures ; pas d'en-têtes CORS ; corps limité à 64 Ko.
- Relais limité aux IP déclarées et aux routes AxeOS utiles (`/api/system/info`, `PATCH /api/system`, `POST /api/system/restart`).
- `config.json` écrit en mode 600 ; mot de passe stratum jamais journalisé.
- CSP stricte sur la page : `default-src 'self'`, aucun script inline.

## 9. Interface

Français, identité « cockpit » (thème sombre par défaut, variante claire, axeos D-034), polices embarquées, WCAG 2 AA dans les deux thèmes, utilisable au clavier, `prefers-reduced-motion` respecté, sans build (HTML + CSS + JS modules natifs). Pied de page : « Créé par Arnaud (Patart50) · Soutenir le projet », le lien mène à la section « Auteur et soutien ». Adresses de don et QR codes générés dans la page : axeos D-011, D-037.

## 10. Compatibilité

Testé en v1 sur un LuckyMiner LV07 Pro (firmware LuckyMiner 1.0.0, chez Arnaud). Tableau « Testé sur » dans le README (modèle, version AxeOS, testeur), complété par les retours. Les champs absents d'un firmware sont gérés comme « non disponible », jamais comme une erreur bloquante.

## 11. Qualité

- Tests pytest (dépendance de développement seulement) : validation des fiches, contrôle d'adresse BTC, détection, construction du PATCH, jeton, filtre `Host`, relais limité ; faux serveur AxeOS en local pour la bascule complète.
- ruff ; CI GitHub Actions : Ubuntu sur Python 3.10 à 3.13, Windows et macOS sur 3.13, image Docker, comparaison des données de soutien au dernier tag de commun-crypto.
- Vérification dans Chromium (axe-core) avant chaque PR.
- Aucune IP, adresse ou nom de worker réel dans le dépôt : exemples en `192.0.2.x` (plage de documentation) et adresses de test.

## 12. Jalons

- **J0 à J2** — livrés (v0.3.0) : serveur, sécurité, paramétrage, Docker, raccourcis, bouton Arrêter, pools Solo / Partagé, onglet par mineur, bascule, pool de secours.
- **J3** — livré (v0.4.0, v0.4.1 design cockpit, v0.5.0 onglet Cumul et consommation) : historique SQLite et graphiques (§ 13, § 14), cumuls (§ 15).
- **J4** — livré (v0.6.1) : stats du site du pool (§ 16).
- **J5** — livré (v0.6.0) : flux de logs, visualiseur des résolutions ASIC, meilleure share, blocs trouvés, console (§ 17, § 19).
- **J6** — livré (v0.6.0) : rentabilité et espérance de bloc (§ 18, § 19).
- **J7** — livré (v0.7.0, D-037) : bascule groupée, import/export JSON des pools, page « À propos et limites » avec auteur, soutien, adresses de don et QR codes.
- **J8** — livré (v1.0.0, axeos D-038) : relecture (serveur, SPEC), README avec captures et « Testé sur ».

## 13. Historique (SQLite)

- Base `axeos-cockpit.db` à côté de `config.json` (volume `/data` sous Docker), module `sqlite3` de Python : aucune dépendance (axeos D-026).
- Un échantillon par mineur et par minute : hashrate, températures (puce, VR), puissance, tension, shares acceptées et rejetées, meilleure share de la session, pool détecté (principal ou secours utilisé).
- Conservation (choix d'Arnaud) : 30 jours au détail minute, puis agrégé à l'heure (moyenne, min, max) pendant un an ; purge au-delà. Les blocs trouvés ne sont jamais purgés.
- Un mineur retiré garde son historique jusqu'à la purge ; « Effacer l'historique » proposé au retrait.

## 14. Graphiques (onglet de chaque mineur)

- Quatre courbes (choix d'Arnaud) : hashrate ; températures ; puissance et efficacité (J/TH) ; shares acceptées, rejetées et meilleure share.
- Périodes : 1 h, 24 h, 7 j, 30 j, 1 an. Changement de pool marqué sur l'axe du temps.
- Dessinées en SVG par la page, sans bibliothèque (axeos D-027) ; chaque graphique a son résumé texte et un tableau des valeurs accessible au clavier et aux lecteurs d'écran.

## 15. Cumul (onglet « Cumul », D-035)

- Trois niveaux : tout le parc, **par asset** (tous les pools d'un même coin), **par pool** réellement utilisé (axeos D-028). Par cumul : nombre de mineurs, hashrate total, puissance totale, efficacité moyenne (W ÷ TH/s), shares cumulées, meilleure share, énergie et coût sur la période (24 h, 7 j, 30 j), part du hashrate du parc, graphique du hashrate cumulé (et de la puissance pour le parc).
- La Vue d'ensemble garde les cartes groupées par pool avec un bandeau court (en ligne, hashrate, puissance) et un panneau **Consommation électrique** : puissance totale, énergie et coût sur 24 h, projections jour et 30 jours, une ligne par mineur.
- Seuls les mineurs encore déclarés comptent dans un cumul.
- Un mineur dont le pool n'est pas dans la liste est rangé dans « Pool inconnu » ; un mineur hors ligne compte pour 0.

## 16. Stats de pool

- Chaque fiche de pool peut recevoir une **URL de stats** et un **format** (axeos D-029). Formats intégrés au départ : CKPool, Public-Pool, Miningcore, Offchain. Pour un autre pool : « Autre (affichage brut) », qui affiche les valeurs numériques du JSON telles quelles.
- L'URL se trouve avec les outils du navigateur : sur la page de stats du pool, F12 → onglet Réseau (Network) → filtre « Fetch/XHR » → recharger → la requête qui renvoie un JSON avec son adresse. Guide pas à pas dans l'onglet Pools et le README.
- Un format non reconnu fait l'objet d'une issue GitHub (modèle « Nouveau format de stats de pool » avec un exemple de JSON anonymisé) ; il est intégré au fil des versions.
- Appel réseau vers Internet, le premier du cockpit : uniquement pour les pools où l'utilisateur a saisi une URL, signalé dans la fiche, toutes les 60 s au plus, côté serveur, sans rien d'autre que ce que l'URL contient (axeos D-030). Les stats sont par compte : plusieurs mineurs sur le même pool y sont déjà cumulés.
- Livré en v0.6.1 : CKPool (`/users/{address}`), Public-Pool (`/api/client/{address}`), Miningcore (URL du pool, puis `/miners/{address}`), Offchain (URL de base, puis `/address/{address}` et `/data.json`), « Autre » (24 premières valeurs numériques). Résumé commun : hashrate 1 h / 24 h, meilleure share et record, dernière share, workers, difficulté réseau, valeurs propres au format ; pour Offchain, fenêtre de comptage, part, sats projetés, rang, probabilité de bloc. Champ `external` de `/api/poolstats` ; `refresh=1` (bouton Rafraîchir) relit après 10 s.

## 17. Meilleure share et blocs trouvés

- Le serveur se connecte au flux de logs de chaque mineur (`ws://<mineur>/api/ws`) avec un client WebSocket écrit en bibliothèque standard (axeos D-031). Il en lit la difficulté réseau (champ nbits de `mining.notify`), la hauteur du bloc (coinbase, BIP34), les shares soumises et les réponses du pool.
- Meilleure share sur 24 h et record par mineur et par pool, comparés à la difficulté réseau.
- Blocs trouvés, fusionnés sans doublon (même pool, même hauteur) : share ≥ difficulté réseau, annonce du pool (« Block N solved by … »), compteur `blockFound` d'AxeOS, API Miningcore quand elle existe. Chaque bloc garde le nom du pool et l'heure, et n'est jamais purgé.
- Un mineur dont le firmware n'a pas `/api/ws` garde la meilleure share de session lue sur `/api/system/info`.

## 18. Rentabilité

- Réglages : prix du kWh (€, livré en v0.5 avec la consommation électrique, D-035), puissance fixe ajoutée (alimentation, switch…).
- Énergie consommée calculée depuis l'historique (puissance × temps), par pool et par jour.
- Cours de l'asset en euros : service public de cours (CoinPaprika, comme le cockpit d'origine), **désactivé par défaut**, à activer dans les réglages, signalé, cache 5 min ; seul l'identifiant de l'asset est envoyé.
- Montants en `Decimal`, jamais en `float` (principe du programme).
- Espérance de bloc pour un pool solo : temps moyen = difficulté réseau × 2³² ÷ hashrate, probabilité sur 24 h et 30 j, avec un rappel que l'écart réel peut être très grand.

## 19. Direct, visualiseur, pool, rentabilité, blocs (v0.6, D-036)

- **Flux** : un fil par mineur lit `ws://<mineur>/api/ws` (client WebSocket RFC 6455, bibliothèque standard), reconnexion 5 s → 60 s. Lignes reconnues : `asic_result` (ASIC, nonce, diff, « of » vardiff), `stratum_api tx mining.submit`, `rx` résultat (acceptée / refusée + motif), `mining.notify` (job, nbits → difficulté réseau, merkle), `mining.set_difficulty`, `power` (vout, iout). Codes couleur ANSI retirés.
- **Événements** numérotés en mémoire (20 000 au plus) ; `GET /api/live?<portée>&since=<seq>[&logs=1]` renvoie la suite (une page qui s'ouvre reçoit les 5 dernières minutes). Portée : `miner=<id>`, `pool=<id|inconnu>`, `coin=<symbole|?>` ou `all=1`.
- **Shares** jugées par la pool enregistrées (table `shares`, 30 jours), record par mineur et par pool (`records`), **blocs** = share ≥ difficulté réseau (`blocks`, gardés). Latence = réponse de la pool − envoi.
- `GET /api/poolstats` : meilleure share, acceptées et rejetées sur 24 h, meilleure share par heure, rejets par motif, best ever local, hashrate moyen 1 h / 24 h, dernière share, difficulté réseau.
- `GET /api/economics?period=24h|7d|30d|all` : énergie (historique) × prix du kWh, blocs acceptés × récompense saisie × cours (si activés), résultat ; espérance par pool utilisé : temps moyen = difficulté × 2³² ÷ hashrate, P(24 h), P(30 j), coins par jour ; projection par jour. Montants en `Decimal`, rendus en texte.
- Cours CoinPaprika : lus toutes les 10 minutes au plus, **uniquement** si « Cours en ligne » est coché et pour les pools qui ont un identifiant de cours.
- Page : voir D-036 (ordre des blocs, fenêtre de configuration, menu du clic droit, sous-onglets du Cumul).
