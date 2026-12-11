# axeos-cockpit

Cockpit local pour gérer et surveiller vos mineurs AxeOS (Bitaxe, NerdQaxe, LuckyMiner et autres firmwares dérivés d'ESP-Miner) depuis une seule page : plusieurs mineurs, pools solo ou partagés, pool de secours, bascule en un clic, instruments en direct, historique, stats de pool et rentabilité.

![Vue d'ensemble : consommation électrique du parc, bascule groupée et cartes vivantes des mineurs groupées par pool](docs/captures/vue-ensemble.webp)

*Captures faites sur des mineurs simulés : aucune adresse, IP ni worker réel.*

## Fonctions

- **Paramétrage** : vous déclarez vos mineurs par leur adresse IP, l'outil les teste et propose d'importer leur pool actuel.
- **Vue d'ensemble** : consommation électrique du parc et de chaque mineur (puissance, énergie, coût au prix du kWh saisi), puis vos mineurs regroupés par pool, avec leurs instruments en direct, et l'historique global en bas.
- **Un onglet par mineur** : jauge de hashrate, températures, énergie, compteurs (latence stratum, vardiff), **visualiseur des résolutions ASIC en temps réel**, shares envoyées à la pool, stats du pool, rentabilité et espérance de bloc, blocs trouvés, console des logs AxeOS, historique de 1 heure à 1 an. Configuration dans une fenêtre (⚙), actions au clic droit.
- **Cumul** : la même page additionnée, pour tout le parc, par asset ou par pool.
- **Pools solo ou partagés** : en solo, le compte doit être une adresse de paiement (vérifiée avec sa somme de contrôle pour BTC) ; en partagé, c'est le compte du pool. Pool de secours quand le firmware le gère.
- **Bascule groupée** : un même pool (et son secours) sur plusieurs mineurs cochés, l'un après l'autre, avec un résultat par mineur.
- **Import / export des pools** en JSON, pour une sauvegarde ou un autre poste. Le fichier contient vos comptes et mots de passe de pool : gardez-le pour vous.
- **Stats du site du pool** : quatre formats reconnus (CKPool, Public-Pool, Miningcore, Offchain) et un affichage brut pour les autres. Pour qu'un autre pool soit reconnu, ouvrez une issue [« Nouveau format de stats de pool »](https://github.com/Patart50/axeos-cockpit/issues/new?template=format-stats-pool.yml).

![Onglet d'un mineur : bandeau, jauge, températures, énergie, compteurs clés et visualiseur des résolutions ASIC](docs/captures/mineur.webp)

![Suite de l'onglet : résolutions ASIC sur 90 secondes, shares envoyées à la pool, stats du pool et rentabilité](docs/captures/mineur-suite.webp)

![Onglet Cumul : tout le parc additionné, avec sous-onglets par asset et par pool](docs/captures/cumul.webp)

## Principes

- Tourne **sur votre machine** et ne parle qu'aux mineurs que vous déclarez (état et flux de logs). Aucune télémétrie, aucune publicité.
- Vers Internet, seulement ce que vous activez, et c'est signalé : les stats d'un pool si vous saisissez (ou importez) son URL, les cours sur CoinPaprika si vous cochez « Cours en ligne » (désactivé par défaut).
- Un seul fichier Python, **aucune dépendance** à installer (Python 3.10 ou plus récent).
- Votre configuration (IP, adresses, comptes) reste dans `config.json`, et l'historique dans `axeos-cockpit.db`, sur votre disque.
- Protégé contre les pages web malveillantes qui tenteraient de reconfigurer vos mineurs : jeton par démarrage, contrôle des en-têtes `Host` et `Origin`, aucun CORS (voir [`docs/SPEC.md`](docs/SPEC.md), § 8).

## Limites

- Un « bloc trouvé » est une share au-dessus de la difficulté réseau acceptée par la pool : sans nœud, le cockpit ne vérifie pas qu'il est entré dans la chaîne.
- L'espérance de bloc est une moyenne. Pour un petit mineur en solo, l'attente réelle se compte en années et peut ne jamais aboutir.
- L'historique n'est enregistré que lorsque le cockpit tourne.
- AxeOS ne renvoie pas les mots de passe stratum : un pool importé depuis un mineur prend « x », à corriger dans sa fiche si votre pool en demande un.
- Un seul poste : le cockpit n'est joignable que depuis la machine qui le lance.
- Outil fourni sans garantie. Rien ici n'est un conseil financier ou fiscal.

## Lancement

Python 3.10 ou plus récent, rien à installer :

```sh
python3 axeos_cockpit.py
```

Le navigateur s'ouvre sur `http://127.0.0.1:8090/`. Au premier lancement, l'onglet **Paramétrage** vous demande l'adresse IP de chaque mineur (affichée sur son écran ou dans l'interface de votre box).

Pour arrêter : bouton **✕ Arrêter** en haut de la page (ou Ctrl+C dans le terminal). Vos mineurs continuent de miner.

### Raccourci sur le bureau

```sh
python3 axeos_cockpit.py --raccourci
```

Crée un raccourci « axeos-cockpit » sur le bureau (et dans le menu des applications sous Linux). Sous Windows, il lance le cockpit sans fenêtre noire ; sous Linux GNOME, faites un clic droit sur l'icône puis « Autoriser le lancement » la première fois. Si vous avez téléchargé le dossier, vous pouvez aussi double-cliquer sur le fichier de votre système dans `lanceurs/`.

Le port 8090 est déjà pris sur votre machine ? Donnez-en un autre au raccourci, il le gardera :

```sh
python3 axeos_cockpit.py --raccourci --port 8033
```

Double-cliquer alors que le cockpit tourne déjà rouvre simplement la page.

**Le raccourci ne semble rien faire ?** Ouvrez `http://127.0.0.1:8090/` à la main : si la page s'affiche, le cockpit tourne et seul le navigateur ne s'est pas ouvert. Sinon, lisez `axeos-cockpit.log` à côté de `config.json` (dans le dossier du cockpit) : le raccourci y écrit ce qui s'est passé. Après une mise à jour, recréez le raccourci avec `--raccourci`.

### Docker

```sh
docker compose up -d
```

Puis `http://127.0.0.1:8090/`. La configuration et l'historique sont gardés dans le volume `axeos-data` ; `docker compose down` arrête le cockpit (pas de bouton « Arrêter » dans ce mode). Déclarez vos mineurs **par leur IP** : les noms `.local` ne fonctionnent pas dans un conteneur.

Par défaut, seule la machine qui fait tourner Docker peut ouvrir le cockpit. Pour l'ouvrir depuis un autre poste, remplacez `127.0.0.1:8090:8090` par `8090:8090` dans `docker-compose.yml` : **toute personne de votre réseau pourra alors reconfigurer vos mineurs**. Si vous changez le port côté machine (ex. `127.0.0.1:9000:8090`), ajoutez `command: ["--public-port", "9000"]`.

### Options

`--port 8091`, `--config ~/mineurs.json`, `--no-browser`, `--journal` (messages dans `axeos-cockpit.log`). `--host 0.0.0.0` rend le cockpit joignable depuis votre réseau : toute personne de ce réseau pourrait alors reconfigurer vos mineurs ; à éviter.

### Stats du site de votre pool

Dans l'onglet **Pools**, la fiche d'un pool accepte une URL de stats et un format. Pour trouver l'URL : ouvrez la page de vos stats sur le site du pool, puis F12 → onglet Réseau (Network) → filtre « Fetch/XHR » → rechargez la page → cliquez sur la requête dont la réponse contient vos chiffres → copiez son URL et remplacez votre adresse par `{address}`.

## Testé sur

| Mineur | Firmware | Puce | Ce qui est vérifié |
|---|---|---|---|
| LuckyMiner LV07 Pro | LuckyMiner 1.0.0 | BM1370 | essai en direct par l'auteur : détection, bascule, pool de secours, flux de logs, instruments, historique, stats de pool |

Les autres firmwares dérivés d'ESP-Miner devraient fonctionner : un champ absent est affiché comme « non disponible », jamais comme une erreur. Vos retours (modèle, firmware, ce qui marche) sont les bienvenus dans les issues.

## Développement

```sh
pip install "pytest>=8" "ruff>=0.6"
ruff check .
pytest -q
```

Une branche et une PR par jalon. Spécification dans [`docs/SPEC.md`](docs/SPEC.md), décisions numérotées dans [`docs/DECISIONS.md`](docs/DECISIONS.md), historique des versions dans [`CHANGELOG.md`](CHANGELOG.md). Bibliothèque tierce copiée telle quelle : voir [`static/vendor/LISEZMOI.md`](static/vendor/LISEZMOI.md).

## Auteur et soutien

Créé par [Arnaud (Patart50)](https://github.com/Patart50). axeos-cockpit est libre et gratuit, sans publicité ni télémétrie. Si l'outil vous rend service, vous pouvez soutenir son développement :

- [GitHub Sponsors](https://github.com/sponsors/Patart50)
- Bitcoin (réseau Bitcoin uniquement) : `bc1qd5j0yrrxp6wrk5ds0xne97hdrz5fvxjl8q22p4`
- Ethereum et réseaux EVM : `0x7e4b6bad06813506b724b5ea3cc9545a7b97eba4`

Les mêmes adresses, avec leurs QR codes, sont dans l'onglet « À propos » du cockpit. Vérifiez toujours l'adresse avant d'envoyer : une transaction crypto ne s'annule pas.

## Licence

[AGPL-3.0](LICENSE).
