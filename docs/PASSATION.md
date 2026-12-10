# axeos-cockpit — Passation

Dernière mise à jour : 10 déc. 2026 (J1 bis).

## État

- J0 à J3 fusionnés (PR #1 à #8, v0.4.0) ; spec v0.2 fusionnée (PR #7) ; décisions toutes confirmées (D-032).
- Après J3, Arnaud trouve l'interface austère (« on perd le côté fun… le but c'est de voir quelque chose de vivant ») et demande son design d'origine. J3 bis en PR (branche `j3bis-design-cockpit`, v0.4.1) : identité « cockpit » (D-034), carte vivante par mineur (jauge, anneaux, ventilateur, barre de puissance, chiffres animés), même carte en grand dans l'onglet du mineur. Vérifié dans Chromium : axe-core sans violation dans les deux thèmes, sur tous les onglets.
- Un seul poste pour l'instant (D-019).

## À faire par Arnaud

1. Essayer la branche de la PR sur le LV07 et dire si c'est assez vivant (prochaines pistes possibles : flux de logs en direct et visualiseur des shares de son cockpit, popup « bloc trouvé » avec confettis — voir J5).
2. Fusionner la PR.

## Ensuite (Claude)

J4 : stats de pool (SPEC § 16, D-029, D-030), au style cockpit (bandeau partagé type Offchain avec compte à rebours) : champ « URL de stats » et format par fiche, formats CKPool, Public-Pool, Miningcore, Offchain, « Autre (affichage brut) », guide F12, modèle d'issue. Demander à Arnaud des exemples de JSON (anonymisés) de ses pools.

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Sous Windows, `SO_REUSEADDR` laisse deux serveurs partager un port : `CockpitServer` demande `SO_EXCLUSIVEADDRUSE` (trouvé par la CI Windows, qui restait bloquée).
- Sous Windows, le raccourci passe par `pythonw` : aucune sortie console, les erreurs de démarrage (port pris par un autre logiciel) sont silencieuses.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`).
