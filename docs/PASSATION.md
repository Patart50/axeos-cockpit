# axeos-cockpit — Passation

Dernière mise à jour : 10 déc. 2026 (J1 bis).

## État

- J0 à J1 ter fusionnés (PR #1 à #4). J1 essayé sur le LV07 : fonctionne.
- Raccourci Linux d'Arnaud (Python 3.14, `/usr/bin/python3.14`) : le journal de J1 ter a montré la vraie cause, le port 8090 déjà pris par un autre logiciel ; `--raccourci --port 8033` ne gardait pas le port. J1 quater en PR (branche `j1quater-port-raccourci`, v0.2.2) : le raccourci reprend `--port` et `--config` (D-021).
- Un seul poste pour l'instant ; code d'accès réseau reporté (D-019).
- Décisions à confirmer : D-006, D-007, D-009, D-011, D-012, D-013, D-015.

## À faire par Arnaud

1. Sur la branche de la PR : `python3 axeos_cockpit.py --raccourci --port 8033`, puis cliquer sur le raccourci.
2. Fusionner la PR J1 quater si c'est réglé.

## Ensuite (Claude)

J2 : fiches de pools (Solo / Partagé, contrôle d'adresse BTC), import du pool actuel d'un mineur, onglet par mineur, bascule (`PATCH /api/system` puis `POST /api/system/restart`, suivi 120 s), pool de secours. Vérifier sur l'appareil que `fallbackStratumPassword` est accepté en écriture.

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Sous Windows, `SO_REUSEADDR` laisse deux serveurs partager un port : `CockpitServer` demande `SO_EXCLUSIVEADDRUSE` (trouvé par la CI Windows, qui restait bloquée).
- Sous Windows, le raccourci passe par `pythonw` : aucune sortie console, les erreurs de démarrage (port pris par un autre logiciel) sont silencieuses.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`).
