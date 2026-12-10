# axeos-cockpit — Spécification v0.1

État : v0.1 acceptée par Arnaud le 10 déc. 2026 ; J0 à J1 ter fusionnés, J1 quater (port du raccourci) en relecture. Un seul poste pour l'instant (axeos D-019). Décisions proposées par Claude à confirmer : axeos D-006, D-007, D-009, D-011, D-012, D-013, D-015. Décisions : `DECISIONS.md` (« axeos D-xxx »).

## 1. Objet

Interface locale pour gérer **les pools de plusieurs mineurs AxeOS** (Bitaxe, NerdQaxe, LuckyMiner, et tout firmware dérivé d'ESP-Miner) depuis une seule page : voir sur quel pool est chaque mineur, basculer en un clic, régler le pool de secours.

Version simplifiée d'un cockpit privé pour LuckyMiner LV07 Pro, repartie de zéro : aucun code ni aucune donnée de ce cockpit n'est recopié tel quel.

Hors périmètre v1 : stats des pools externes, historique des shares, blocs trouvés, nœud RPC, merged mining, rentabilité, cours, console de logs, graphique des résolutions, réglages matériels (fréquence, tension, ventilateur).

## 2. Utilisateurs

Mineur particulier avec 1 à 20 machines AxeOS sur son réseau local. Sait trouver l'IP de son mineur et lancer une commande Python. Pas forcément développeur.

## 3. Fonctionnement général

- Un seul fichier Python (`axeos_cockpit.py`), **bibliothèque standard uniquement**, Python 3.10+ (axeos D-002).
- `python3 axeos_cockpit.py` → serveur sur `http://127.0.0.1:8090/`, la page s'ouvre dans le navigateur.
- Le serveur sert la page (HTML, CSS, JS sans build) et relaie les appels vers les mineurs déclarés, **et seulement eux** (axeos D-006).
- Configuration dans `config.json` à côté du script (ou `--config <chemin>`), jamais versionné (axeos D-018).
- Lancement par raccourci (`--raccourci`, ou fichiers de `lanceurs/`) et arrêt par le bouton « ✕ Arrêter » de la page (axeos D-017). Relancer un cockpit déjà ouvert rouvre la page.
- Variante Docker : image non root en lecture seule, port publié sur 127.0.0.1, configuration dans le volume `/data`, pas de bouton « Arrêter » (axeos D-016).
- Aucun appel hors du réseau local, aucune télémétrie, aucun CDN.

## 4. Écrans (onglets)

1. **Paramétrage** — affiché d'office au premier lancement (aucun mineur déclaré).
   - Ajouter un mineur : nom, adresse IP (ou nom d'hôte local), nom de worker.
   - Bouton « Tester » : lit `/api/system/info` (axeos D-013), affiche modèle (`minerModel` ou `deviceModel`, `ASICModel`, `boardVersion`), version du firmware, hashrate, pool actuel et pool de secours. Le mineur n'est enregistré qu'après un test réussi ou une confirmation explicite.
   - Proposer d'importer le pool actuel du mineur dans la liste des pools s'il n'y est pas.
   - Modifier, supprimer, réordonner les mineurs.
2. **Vue d'ensemble** — une carte par mineur, **regroupées par asset** (coin du pool détecté ; « Pool inconnu » sinon). Par carte : nom, en ligne ou non, hashrate, shares OK / rejetées, pool principal (badge Solo / Partagé), pool de secours, pool réellement utilisé (principal ou secours).
3. **Un onglet par mineur** — détail du mineur, choix du pool principal et du pool de secours parmi la liste, bouton « Appliquer » (confirmation, puis redémarrage et suivi).
4. **Pools** — liste, ajout, modification, suppression, import et export JSON.
5. **À propos et limites** — mode d'emploi court, compatibilité, sécurité, section « Auteur et soutien ».

Bascule groupée : depuis la vue d'ensemble, appliquer un même pool à plusieurs mineurs cochés (un PATCH et un redémarrage par mineur, l'un après l'autre).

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
- Toute requête qui modifie quelque chose exige un jeton aléatoire généré au démarrage, injecté dans la page, envoyé en en-tête `X-Cockpit-Token` ; refus sinon.
- En-tête `Host` vérifié (protection contre le DNS rebinding) ; pas d'en-têtes CORS.
- Relais limité aux IP déclarées et aux routes AxeOS utiles (`/api/system/info`, `PATCH /api/system`, `POST /api/system/restart`).
- `config.json` écrit en mode 600 ; mot de passe stratum jamais journalisé.
- CSP stricte sur la page : `default-src 'self'`, aucun script inline.

## 9. Interface

Français, thème clair et sombre (tokens de `commun-crypto/theme.css`, polices embarquées), WCAG 2 AA, utilisable au clavier, sans build (HTML + CSS + JS modules natifs). Pied de page : « Créé par Arnaud (Patart50) · Soutenir le projet ». Adresses de don et QR codes : voir axeos D-011.

## 10. Compatibilité

Testé en v1 au minimum sur un LuckyMiner LV07 Pro. Tableau « Testé sur » dans le README (modèle, version AxeOS, testeur), complété par les retours. Les champs absents d'un firmware sont gérés comme « non disponible », jamais comme une erreur bloquante.

## 11. Qualité

- Tests pytest (dépendance de développement seulement) : validation des fiches, contrôle d'adresse BTC, détection, construction du PATCH, jeton, filtre `Host`, relais limité ; faux serveur AxeOS en local pour la bascule complète.
- ruff ; CI GitHub Actions sur Python 3.10 à 3.13.
- Vérification dans Chromium (axe-core) avant chaque PR.
- Aucune IP, adresse ou nom de worker réel dans le dépôt : exemples en `192.0.2.x` (plage de documentation) et adresses de test.

## 12. Jalons

- **J0** — spec, décisions, squelette du dépôt, LICENSE AGPL-3.0, CI.
- **J1** — serveur, sécurité (§ 8), Paramétrage, lecture d'état, Vue d'ensemble en lecture seule.
- **J1 bis** — Docker, raccourcis de lancement, bouton « Arrêter » (demande d'Arnaud après l'essai de J1).
- **J1 ter** — raccourci Linux fiable (ouverture du navigateur par `xdg-open`) et journal `--journal` (axeos D-020).
- **J1 quater** — le raccourci garde `--port` et `--config` (axeos D-021).
- **J2** — Pools (solo / partagé), onglet par mineur, bascule avec suivi, pool de secours.
- **J3** — regroupement par asset, bascule groupée, import/export JSON, À propos et soutien.
- **J4** — relecture, README (installation, compatibilité, sécurité), v1.0.0.
