# axeos-cockpit — Passation

Dernière mise à jour : 10 déc. 2026 (J1 bis).

## État

- J0 (PR #1) et J1 (PR #2) fusionnés. Arnaud a essayé J1 sur son LV07 Pro : fonctionne.
- J1 bis en PR (branche `j1bis-docker-raccourcis`, v0.2.0), demandé après l'essai : bouton « ✕ Arrêter » (D-017), `--raccourci` et `lanceurs/` (D-017), Docker (D-016), config à côté du script et réouverture si déjà lancé (D-018). 76 tests ; CI élargie à Windows, macOS et à un job Docker (construction, lecture seule, Host refusé, arrêt refusé, écriture dans `/data`, uid 10001).
- L'image Docker n'a pas pu être construite dans la session Claude (pas de démon Docker) : c'est le job CI qui la vérifie.
- Décisions à confirmer : D-006, D-007, D-009, D-011, D-012, D-013, D-015.

## À faire par Arnaud

1. Essayer `python3 axeos_cockpit.py --raccourci`, lancer par le raccourci, arrêter par le bouton ; essayer `docker compose up -d`.
2. Relire et fusionner la PR J1 bis.
3. Dire si l'accès au cockpit depuis un autre poste du réseau (Docker sur un serveur) est voulu : il faudrait alors un code d'accès (non prévu, voir D-016).

## Ensuite (Claude)

J2 : fiches de pools (Solo / Partagé, contrôle d'adresse BTC), import du pool actuel d'un mineur, onglet par mineur, bascule (`PATCH /api/system` puis `POST /api/system/restart`, suivi 120 s), pool de secours. Vérifier sur l'appareil que `fallbackStratumPassword` est accepté en écriture.

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Sous Windows, `SO_REUSEADDR` laisse deux serveurs partager un port : `CockpitServer` demande `SO_EXCLUSIVEADDRUSE` (trouvé par la CI Windows, qui restait bloquée).
- Sous Windows, le raccourci passe par `pythonw` : aucune sortie console, les erreurs de démarrage (port pris par un autre logiciel) sont silencieuses.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`).
