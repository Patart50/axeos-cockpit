# axeos-cockpit — Passation

Dernière mise à jour : 10 déc. 2026 (J1 bis).

## État

- J0, J1, J1 bis fusionnés (PR #1 à #3). J1 essayé sur le LV07 : fonctionne.
- Le raccourci Linux créé par J1 bis « ne fait rien » chez Arnaud (créé, autorisé à l'exécution). Le serveur démarre bien sans terminal (test ajouté) ; cause la plus probable : navigateur non ouvert par `webbrowser`. J1 ter en PR (branche `j1ter-raccourci-journal`, v0.2.1) : `xdg-open` d'abord, journal `--journal` (D-020). Cause réelle à confirmer avec le journal d'Arnaud.
- Un seul poste pour l'instant ; code d'accès réseau reporté (D-019).
- Décisions à confirmer : D-006, D-007, D-009, D-011, D-012, D-013, D-015.

## À faire par Arnaud

1. Sur la branche de la PR : recréer le raccourci (`python3 axeos_cockpit.py --raccourci`), cliquer dessus.
2. Si rien ne s'ouvre : essayer `http://127.0.0.1:8090/` à la main, et envoyer le contenu de `axeos-cockpit.log` (à côté de `config.json`), plus la distribution et l'environnement de bureau (GNOME, KDE…).
3. Fusionner la PR J1 ter si c'est réglé.

## Ensuite (Claude)

J2 : fiches de pools (Solo / Partagé, contrôle d'adresse BTC), import du pool actuel d'un mineur, onglet par mineur, bascule (`PATCH /api/system` puis `POST /api/system/restart`, suivi 120 s), pool de secours. Vérifier sur l'appareil que `fallbackStratumPassword` est accepté en écriture.

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Sous Windows, `SO_REUSEADDR` laisse deux serveurs partager un port : `CockpitServer` demande `SO_EXCLUSIVEADDRUSE` (trouvé par la CI Windows, qui restait bloquée).
- Sous Windows, le raccourci passe par `pythonw` : aucune sortie console, les erreurs de démarrage (port pris par un autre logiciel) sont silencieuses.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`).
