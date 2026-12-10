# axeos-cockpit — Passation

Dernière mise à jour : 10 déc. 2026 (J1 bis).

## État

- J0 à J2 fusionnés (PR #1 à #6, v0.3.0), essayés par Arnaud sur son LV07 : tout fonctionne.
- Spec v0.2 (PR #7, D-025 à D-031) acceptée par Arnaud ; toutes les décisions en attente confirmées (D-032).
- J3 en PR (branche `j3-historique-graphiques`, v0.4.0, contient le commit de la spec) : historique SQLite (D-026, D-033), graphiques SVG dans l'onglet de chaque mineur (D-027), Vue d'ensemble regroupée par pool avec cumul et courbe 24 h (D-028). 139 tests ; vérifié dans Chromium avec 7 jours d'historique synthétique (axe-core sans violation, clair et sombre, mobile).
- Un seul poste pour l'instant (D-019).

## À faire par Arnaud

1. Fusionner la PR #7 (spec) puis la PR J3, ou directement la PR J3 (elle contient la spec).
2. Laisser tourner le cockpit quelques heures pour voir les courbes se remplir.

## Ensuite (Claude)

J4 : stats de pool (SPEC § 16, D-029, D-030) : champ « URL de stats » et format par fiche, formats CKPool, Public-Pool, Miningcore, Offchain, « Autre (affichage brut) », guide F12, modèle d'issue. Demander à Arnaud des exemples de JSON (anonymisés) de ses pools.

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Sous Windows, `SO_REUSEADDR` laisse deux serveurs partager un port : `CockpitServer` demande `SO_EXCLUSIVEADDRUSE` (trouvé par la CI Windows, qui restait bloquée).
- Sous Windows, le raccourci passe par `pythonw` : aucune sortie console, les erreurs de démarrage (port pris par un autre logiciel) sont silencieuses.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`).
