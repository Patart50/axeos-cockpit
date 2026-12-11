# axeos-cockpit — Passation

Dernière mise à jour : 11 déc. 2026 (v1.0.0, J8 en PR).

## État

- v0.6.1 fusionnée (PR #11) : J0 à J6 livrés. 164 tests, CI verte.
  - v0.4.x : historique SQLite, graphiques, design « cockpit » (D-034).
  - v0.5.0 (PR #10) : onglet Cumul (parc, asset, pool), consommation électrique et prix du kWh (D-035).
  - v0.6.0 : page du cockpit d'origine dans l'onglet de chaque mineur et dans le Cumul : flux de logs AxeOS lu côté serveur, visualiseur des résolutions ASIC, stats de pool locales, rentabilité, blocs, console, clic droit, configuration en fenêtre (D-036). Essayée par Arnaud sur son matériel : « tout fonctionne ».
  - v0.6.1 : stats du site du pool (CKPool, Public-Pool, Miningcore, Offchain, brut), bouton « Ouvrir ↗ », historique global en bas.
- v0.7.0 fusionnée (PR #13, D-037) : bascule groupée, import/export JSON des pools, onglet « À propos » avec auteur et soutien (QR codes locaux, job CI `soutien`), modèle d'issue « Nouveau format de stats de pool ». - v1.0.0 (PR en cours, D-038) : relecture du serveur (un correctif : import d'une fiche avec URL de stats signalé), SPEC remise à jour, README de la v1 avec captures synthétiques (`docs/captures/`). 175 tests (dont 1 qui ne tourne qu’en CI, comparaison avec commun-crypto).
- Un seul poste pour l'instant (D-019).
- Les documents du Project étaient restés à la v0.4.1 : resynchronisés le 11 déc. 2026.

## À faire par Arnaud

0. Fusionner la PR commun-crypto #6 et poser le tag `v1.3.1` (QR Bitcoin = adresse seule, D-039) : sans ce tag, le job CI `soutien` de cette PR reste rouge.
1. Essayer la branche sur le LV07 avant de fusionner : onglet « À propos » (scanner un QR avec un wallet, sans envoyer), export puis import des pools. La bascule groupée ne se teste qu'avec deux mineurs.
2. Relire et fusionner la PR v1.0.0, puis poser le tag `v1.0.0` et créer la release (texte : section 1.0.0 du CHANGELOG).
3. Le label `format de stats` est créé (11 déc. 2026).

## Après la v1.0 (pistes, rien de décidé)

- Accès depuis un autre poste du réseau avec code d'accès (reporté par D-019).
- Nouveaux formats de stats de pool, au fil des issues.
- « Testé sur » : compléter avec les retours (Bitaxe, NerdQaxe).
- Captures : régénérées par un script hors dépôt (`/home/claude/work/demo_captures.py` dans la session de J8 : démo synthétique, flux de logs simulé par `socketpair`) ; à refaire si l'interface change beaucoup.

## Points d'attention

- Adresses de don : modifier uniquement dans commun-crypto, puis recopier dans `static/support.js` ; le job CI `soutien` échoue tant que les deux diffèrent.
- `static/vendor/` est en `-text` dans `.gitattributes` : sans cela, Git sous Windows convertit les fins de ligne et l'empreinte SHA-256 de `qrcode.js` ne correspond plus (trouvé par la CI Windows).
- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Sous Windows, `SO_REUSEADDR` laisse deux serveurs partager un port : `CockpitServer` demande `SO_EXCLUSIVEADDRUSE` (trouvé par la CI Windows, qui restait bloquée).
- Sous Windows, le raccourci passe par `pythonw` : aucune sortie console, les erreurs de démarrage (port pris par un autre logiciel) sont silencieuses.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`).
- Les commits v0.5.0 à v0.6.1 viennent d'une autre session Claude : relire `docs/` du dépôt avant chaque reprise, c'est la source à jour.
