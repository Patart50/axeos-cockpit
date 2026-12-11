# axeos-cockpit — Passation

Dernière mise à jour : 11 déc. 2026 (v0.6.1, après relecture du dépôt).

## État

- v0.6.1 fusionnée (PR #11) : J0 à J6 livrés. 164 tests, CI verte.
  - v0.4.x : historique SQLite, graphiques, design « cockpit » (D-034).
  - v0.5.0 (PR #10) : onglet Cumul (parc, asset, pool), consommation électrique et prix du kWh (D-035).
  - v0.6.0 : page du cockpit d'origine dans l'onglet de chaque mineur et dans le Cumul : flux de logs AxeOS lu côté serveur, visualiseur des résolutions ASIC, stats de pool locales, rentabilité, blocs, console, clic droit, configuration en fenêtre (D-036). Essayée par Arnaud sur son matériel : « tout fonctionne ».
  - v0.6.1 : stats du site du pool (CKPool, Public-Pool, Miningcore, Offchain, brut), bouton « Ouvrir ↗ », historique global en bas.
- Un seul poste pour l'instant (D-019).
- Les documents du Project étaient restés à la v0.4.1 : resynchronisés le 11 déc. 2026.

## Reste avant la v1.0.0

1. **Auteur et soutien (obligatoire du programme, D-011)** : page « À propos et limites » avec auteur, GitHub Sponsors, adresses de don et QR codes générés localement ; adresses copiées depuis `commun-crypto/src/support.ts` et comparées en CI au dernier tag. Pour l'instant, seul le pied de page existe.
2. **Modèle d'issue** « Nouveau format de stats de pool » (SPEC § 16), avec un exemple de JSON anonymisé.
3. **J7** : bascule groupée (même pool sur plusieurs mineurs cochés), import/export JSON des pools.
4. **J8** : relecture, README (captures, « Testé sur » mis à jour avec le LV07 en direct), tag `v1.0.0`.

## À faire par Arnaud

1. Fusionner la PR de documentation (passation, état de la spec).
2. Valider l'ordre de la suite : auteur et soutien d'abord, puis J7, puis J8.

## Ensuite (Claude)

Page « À propos et limites » avec auteur et soutien (QR codes locaux, comparaison CI des adresses), modèle d'issue, puis J7.

## Points d'attention

- Le cockpit privé d'origine (`luckyminer_ui` dans les docs du Project) contient l'adresse, l'IP et le worker d'Arnaud : ne rien en recopier.
- Le firmware LuckyMiner renvoie `minerModel` (« LV07 Pro ») et `version` (« 1.0.0 », version LuckyMiner, pas AxeOS) ; un Bitaxe renvoie `deviceModel`. `hashRate` est en GH/s.
- Sous Windows, `SO_REUSEADDR` laisse deux serveurs partager un port : `CockpitServer` demande `SO_EXCLUSIVEADDRUSE` (trouvé par la CI Windows, qui restait bloquée).
- Sous Windows, le raccourci passe par `pythonw` : aucune sortie console, les erreurs de démarrage (port pris par un autre logiciel) sont silencieuses.
- Vérification navigateur : script Playwright + axe-core hors dépôt ; injecter axe par `page.evaluate` (la CSP bloque `add_script_tag`).
- Les commits v0.5.0 à v0.6.1 viennent d'une autre session Claude : relire `docs/` du dépôt avant chaque reprise, c'est la source à jour.
