# axeos-cockpit

Cockpit local pour gérer les pools de vos mineurs AxeOS (Bitaxe, NerdQaxe, LuckyMiner et autres firmwares dérivés d'ESP-Miner) depuis une seule page : plusieurs mineurs, pools solo ou partagés, pool de secours, bascule en un clic.

> **État : en développement (J1).** Déclarer ses mineurs et voir leur pool fonctionne ; la bascule de pool arrive en J2. Feuille de route : [`docs/SPEC.md`](docs/SPEC.md), § 12.

## Ce que fera la v1

- **Paramétrage** : vous déclarez vos mineurs par leur adresse IP, l'outil les teste.
- **Vue d'ensemble** : tous vos mineurs, regroupés par asset (BTC, BCH, DGB…), avec leur pool actuel.
- **Un onglet par mineur** : choix du pool principal et du pool de secours, puis application (le mineur redémarre).
- **Pools solo ou partagés** : en solo, le compte doit être une adresse de paiement (vérifiée pour BTC) ; en partagé, c'est le compte du pool.
- **Bascule groupée** : un même pool sur plusieurs mineurs à la fois.

## Principes

- Tourne **sur votre machine**, ne parle qu'aux mineurs que vous déclarez. Aucune télémétrie, aucun appel vers Internet.
- Un seul fichier Python, **aucune dépendance** à installer (Python 3.10 ou plus récent).
- Votre configuration (IP, adresses, comptes) reste dans `config.json`, sur votre disque.
- Protégé contre les pages web malveillantes qui tenteraient de reconfigurer vos mineurs (voir `docs/SPEC.md`, § 8).

## Lancement

Python 3.10 ou plus récent, rien à installer :

```sh
python3 axeos_cockpit.py
```

Le navigateur s'ouvre sur `http://127.0.0.1:8090/`. Au premier lancement, l'onglet **Paramétrage** vous demande l'adresse IP de chaque mineur (affichée sur son écran ou dans l'interface de votre box).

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

Créé par [Arnaud (Patart50)](https://github.com/Patart50). Si l'outil vous rend service, vous pouvez soutenir le projet via [GitHub Sponsors](https://github.com/sponsors/Patart50) ; les adresses de don seront affichées dans l'outil (page « À propos et limites »).

## Licence

[AGPL-3.0](LICENSE).
