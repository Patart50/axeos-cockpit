# axeos-cockpit — Passation

Dernière mise à jour : 10 déc. 2026 (J1 bis).

## État

- J0 à J2 fusionnés (PR #1 à #6, v0.3.0). J2 essayé par Arnaud sur son LV07 : tout fonctionne (bascule comprise).
- Après l'essai, Arnaud demande les stats de pool comme son cockpit privé, des graphiques dans les onglets, le cumul par pool dans la Vue d'ensemble, un historique SQLite, la meilleure share, les blocs trouvés et la rentabilité. Spec v0.2 rédigée (§ 13 à § 18), décisions D-025 à D-031, nouveaux jalons J3 à J8.
- Un seul poste pour l'instant (D-019).

## À faire par Arnaud

1. Relire la spec v0.2 (PR `spec-v02`) et dire « go » ; confirmer D-027, D-030, D-031.

## Ensuite (Claude)

J3 : historique SQLite (D-026), graphiques SVG dans l'onglet de chaque mineur (D-027), Vue d'ensemble regroupée par pool avec cumul (D-028).

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Sous Windows, `SO_REUSEADDR` laisse deux serveurs partager un port : `CockpitServer` demande `SO_EXCLUSIVEADDRUSE` (trouvé par la CI Windows, qui restait bloquée).
- Sous Windows, le raccourci passe par `pythonw` : aucune sortie console, les erreurs de démarrage (port pris par un autre logiciel) sont silencieuses.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`).
