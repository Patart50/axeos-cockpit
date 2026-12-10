# axeos-cockpit — Passation

Dernière mise à jour : 10 déc. 2026 (J0).

## État

- Dépôt créé par Arnaud, accès de l'application Claude donné.
- J0 en PR (branche `j0-squelette`) : licence AGPL-3.0 (copiée depuis commun-crypto `938d1cb`), squelette `axeos_cockpit.py` v0.0.1, tests, ruff, CI Python 3.10 à 3.13, `FUNDING.yml`, docs.
- Spec v0.1 acceptée ; D-006, D-007, D-009, D-011, D-012 à confirmer à la relecture.

## À faire par Arnaud

1. Relire et fusionner la PR J0 ; confirmer ou corriger les décisions proposées.
2. Pas de GitHub Pages (axeos D-002).
3. Pour J1 : coller la réponse JSON de `http://<ip-du-mineur>/api/system/info` (adresse masquée), pour vérifier les champs `fallbackStratum*` et `isUsingFallbackStratum` du firmware LuckyMiner.

## Ensuite (Claude)

J1 : serveur `http.server`, sécurité (SPEC § 8), écran Paramétrage, lecture d'état en tâche de fond, Vue d'ensemble en lecture seule, faux serveur AxeOS pour les tests.

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Idées à reprendre seulement : nettoyage de l'hôte (`stratum+tcp://`, port collé), détection hôte + port + utilisateur, séquence PATCH puis restart avec délai de grâce.
- `hashRate` d'AxeOS est en GH/s.
