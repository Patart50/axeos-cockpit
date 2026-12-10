# axeos-cockpit — Journal des décisions

Numérotation propre au projet (« axeos D-xxx »). Une décision n'est jamais réécrite : une nouvelle la remplace.

- **D-001** (10 déc. 2026, Arnaud) — Nom du dépôt `axeos-cockpit`, hors de la règle `<sujet>-crypto` du programme : le nom parle aux utilisateurs d'AxeOS. Licence AGPL-3.0.
- **D-002** (10 déc. 2026, Arnaud) — Architecture A : petit serveur Python local, bibliothèque standard uniquement, qui sert la page et relaie vers les mineurs. Exception au « 100 % navigateur » du programme, comme wallet D-002 : une page HTTPS (GitHub Pages) ne peut pas appeler un mineur en HTTP sur le réseau local, et le CORS des firmwares n'est pas garanti. Pas de GitHub Pages pour ce dépôt.
- **D-003** (10 déc. 2026, Arnaud) — Cible : tous les mineurs sous AxeOS (ESP-Miner et dérivés), pas seulement le LV07 Pro.
- **D-004** (10 déc. 2026, Arnaud) — Plusieurs mineurs, sur le même asset ou sur des assets différents, chacun sur son pool, présentés en onglets. Paramétrage de départ où l'on renseigne l'IP de chaque mineur.
- **D-005** (10 déc. 2026, Arnaud) — Périmètre v1 limité aux pools (SPEC § 1). Réécriture à partir de zéro : rien n'est recopié du cockpit privé d'origine, qui contient des données réelles.
- **D-006** (10 déc. 2026, proposée par Claude, à confirmer) — Le serveur ne relaie que vers les mineurs déclarés et les routes AxeOS utiles : pas de proxy ouvert.
- **D-007** (10 déc. 2026, proposée par Claude, à confirmer) — Protection contre une page malveillante : écoute sur 127.0.0.1 par défaut, jeton par démarrage en en-tête `X-Cockpit-Token` sur toute écriture, filtre `Host`, aucun en-tête CORS (SPEC § 8).
- **D-008** (10 déc. 2026, Arnaud ; détail proposé par Claude) — Les pools sont typés « Solo » ou « Partagé ». Le type change le contrôle du compte, le badge et l'aide (SPEC § 5).
- **D-009** (10 déc. 2026, proposée par Claude, à confirmer) — Le worker appartient au mineur, pas au pool : utilisateur stratum = `<compte>.<worker>` quand l'option est cochée. Une fiche de pool sert à plusieurs mineurs.
- **D-010** (10 déc. 2026, Arnaud) — Gestion du pool de secours AxeOS (`fallbackStratum*`), grisée si le firmware ne l'expose pas.
- **D-011** (10 déc. 2026, proposée par Claude, à confirmer) — Auteur et soutien sans build : adresses copiées depuis `commun-crypto/src/support.ts`, comparées en CI au dernier tag de commun-crypto (même principe que wallet D-012). QR codes générés dans le navigateur par une bibliothèque MIT embarquée dans `static/vendor/` (version et empreinte notées en tête), aucun appel réseau.
- **D-012** (10 déc. 2026, proposée par Claude, à confirmer) — Pas de préréglages de pools publics en v1 : rien de vérifié, et les hôtes changent. Départ par import du pool actuel du mineur.
