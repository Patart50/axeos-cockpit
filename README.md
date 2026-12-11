# axeos-cockpit

Cockpit local pour gérer les pools de vos mineurs AxeOS (Bitaxe, NerdQaxe, LuckyMiner et autres firmwares dérivés d'ESP-Miner) depuis une seule page : plusieurs mineurs, pools solo ou partagés, pool de secours, bascule en un clic.

> **État : en développement (v0.7.0), avant la v1.0.0.** Toutes les fonctions prévues sont là ; reste la relecture finale. Feuille de route : [`docs/SPEC.md`](docs/SPEC.md), § 12.

## Ce que fera la v1

- **Paramétrage** : vous déclarez vos mineurs par leur adresse IP, l'outil les teste.
- **Vue d'ensemble** : consommation électrique du parc et de chaque mineur (puissance, énergie, coût au prix du kWh saisi), puis tous vos mineurs regroupés par pool, avec leurs instruments en direct.
- **Cumul** : la même page additionnée, pour tout le parc, par asset ou par pool (sous-onglets).
- **Un onglet par mineur**, comme le cockpit d'origine : jauge, températures, énergie, compteurs (latence stratum, vardiff), **visualiseur des résolutions ASIC en temps réel**, shares envoyées à la pool, stats du pool, rentabilité et espérance de bloc, blocs trouvés, console des logs AxeOS, historique. Configuration dans une fenêtre (⚙), actions au clic droit.
- **Pools solo ou partagés** : en solo, le compte doit être une adresse de paiement (vérifiée pour BTC) ; en partagé, c'est le compte du pool.
- **Bascule groupée** : un même pool sur plusieurs mineurs à la fois.
- **Import / export des pools** en JSON, pour une sauvegarde ou un autre poste (le fichier contient vos comptes et mots de passe de pool : gardez-le pour vous).
- **Stats du site du pool** : quatre formats reconnus (CKPool, Public-Pool, Miningcore, Offchain). Pour un autre pool, ouvrez une issue [« Nouveau format de stats de pool »](https://github.com/Patart50/axeos-cockpit/issues/new?template=format-stats-pool.yml).

## Principes

- Tourne **sur votre machine**, ne parle qu'aux mineurs que vous déclarez (état et flux de logs). Aucune télémétrie. Seule exception, si vous la cochez : la lecture des cours sur CoinPaprika pour la rentabilité.
- Un seul fichier Python, **aucune dépendance** à installer (Python 3.10 ou plus récent).
- Votre configuration (IP, adresses, comptes) reste dans `config.json`, sur votre disque.
- Protégé contre les pages web malveillantes qui tenteraient de reconfigurer vos mineurs (voir `docs/SPEC.md`, § 8).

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

Puis `http://127.0.0.1:8090/`. La configuration est gardée dans le volume `axeos-data` ; `docker compose down` arrête le cockpit (pas de bouton « Arrêter » dans ce mode). Déclarez vos mineurs **par leur IP** : les noms `.local` ne fonctionnent pas dans un conteneur.

Par défaut, seule la machine qui fait tourner Docker peut ouvrir le cockpit. Pour l'ouvrir depuis un autre poste, remplacez `127.0.0.1:8090:8090` par `8090:8090` dans `docker-compose.yml` : **toute personne de votre réseau pourra alors reconfigurer vos mineurs**. Si vous changez le port côté machine (ex. `127.0.0.1:9000:8090`), ajoutez `command: ["--public-port", "9000"]`.

### Options

Options : `--port 8091`, `--config ~/mineurs.json`, `--no-browser`. `--host 0.0.0.0` rend le cockpit joignable depuis votre réseau : toute personne de ce réseau pourrait alors reconfigurer vos mineurs ; à éviter.

## Testé sur

| Mineur | Firmware | Puce | Ce qui est vérifié |
|---|---|---|---|
| LuckyMiner LV07 Pro | LuckyMiner 1.0.0 | BM1370 | réponse `/api/system/info` réelle (tests) ; essai en direct à faire |

Vos retours (modèle, firmware, ce qui marche) sont les bienvenus dans les issues.

## Développement

```sh
pip install "pytest>=8" "ruff>=0.6"
ruff check .
pytest -q
```

Une branche et une PR par jalon. Décisions numérotées dans [`docs/DECISIONS.md`](docs/DECISIONS.md).

## Auteur et soutien

Créé par [Arnaud (Patart50)](https://github.com/Patart50). axeos-cockpit est libre et gratuit, sans publicité ni télémétrie. Si l'outil vous rend service, vous pouvez soutenir son développement :

- [GitHub Sponsors](https://github.com/sponsors/Patart50)
- Bitcoin (réseau Bitcoin uniquement) : `bc1qd5j0yrrxp6wrk5ds0xne97hdrz5fvxjl8q22p4`
- Ethereum et réseaux EVM : `0x7e4b6bad06813506b724b5ea3cc9545a7b97eba4`

Les mêmes adresses, avec leurs QR codes, sont dans l'onglet « À propos » du cockpit. Vérifiez toujours l'adresse avant d'envoyer : une transaction crypto ne s'annule pas.

## Licence

[AGPL-3.0](LICENSE).
