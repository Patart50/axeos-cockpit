# axeos-cockpit — Passation

Dernière mise à jour : 10 déc. 2026 (J1 bis).

## État

- J0 à J1 quater fusionnés (PR #1 à #5) : serveur, paramétrage, Docker, raccourcis (port compris), bouton Arrêter. Raccourci validé par Arnaud.
- J2 en PR (branche `j2-pools-bascule`, v0.3.0) : onglet Pools (Solo / Partagé, contrôle d'adresse BTC, D-022), onglet par mineur, bascule avec suivi (D-023), pool de secours, import du pool actuel (D-024). 129 tests ; parcours complet vérifié dans Chromium avec de faux mineurs (axe-core sans violation, clair et sombre).
- Pas encore vérifié sur un vrai mineur : la bascule elle-même et l'écriture de `fallbackStratumPassword`.
- Un seul poste pour l'instant ; code d'accès réseau reporté (D-019).
- Décisions à confirmer : D-006, D-007, D-009, D-011, D-012, D-013, D-015.

## À faire par Arnaud

1. Sur la branche de la PR : importer le pool actuel du LV07, créer un second pool, basculer, vérifier « Bascule confirmée » et la config dans l'interface AxeOS (pool de secours compris), puis revenir au pool d'origine.
2. Fusionner la PR J2 si c'est bon.

## Ensuite (Claude)

J3 : regroupement par asset dans la Vue d'ensemble, bascule groupée (plusieurs mineurs cochés), import/export JSON des pools, page « À propos et limites » avec auteur, soutien, adresses de don et QR codes (D-011).

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Sous Windows, `SO_REUSEADDR` laisse deux serveurs partager un port : `CockpitServer` demande `SO_EXCLUSIVEADDRUSE` (trouvé par la CI Windows, qui restait bloquée).
- Sous Windows, le raccourci passe par `pythonw` : aucune sortie console, les erreurs de démarrage (port pris par un autre logiciel) sont silencieuses.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`).
