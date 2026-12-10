# axeos-cockpit — Passation

Dernière mise à jour : 10 déc. 2026 (J1).

## État

- J0 fusionné (PR #1).
- J1 en PR (branche `j1-serveur`, v0.1.0) : serveur local stdlib, sécurité (SPEC § 8), Paramétrage (ajout, test, modification, ordre, retrait), lecture d'état toutes les 5 s, Vue d'ensemble en lecture seule (pool principal, secours, celui utilisé). 63 tests, ruff, vérification Chromium (axe-core sans violation en clair et en sombre, aucune requête externe, aucune erreur console).
- Réponse `/api/system/info` du LV07 Pro d'Arnaud reçue et anonymisée dans `tests/fixtures/` (axeos D-014).
- Décisions à confirmer : D-006, D-007, D-009, D-011, D-012, D-013, D-015.

## À faire par Arnaud

1. Essai en direct : `python3 axeos_cockpit.py`, déclarer le LV07 par son IP, vérifier la carte dans la Vue d'ensemble.
2. Relire et fusionner la PR J1.

## Ensuite (Claude)

J2 : fiches de pools (Solo / Partagé, contrôle d'adresse BTC), import du pool actuel d'un mineur, onglet par mineur, bascule (`PATCH /api/system` puis `POST /api/system/restart`, suivi 120 s), pool de secours. Vérifier sur l'appareil que `fallbackStratumPassword` est accepté en écriture.

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`, ce qui confirme qu'elle fonctionne).
