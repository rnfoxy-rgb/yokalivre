# Yokalivré

Moteur de recherche des boutiques en ligne qui expédient vers les territoires d'outre-mer.

On tape ce qu'on cherche, on choisit son territoire, et on obtient les boutiques
qui vendent ce type d'article **et** qui livrent chez soi, avec la page de la
boutique qui atteste la livraison et la date de la dernière vérification.

## Comment c'est fait

- `index.html` — la page et sa mise en forme
- `app.js` — interrogation de la base et affichage
- `lexique.js` — dictionnaire des univers (auto, électroménager, jardin…)
  qui relie un mot tapé aux boutiques concernées

Les données vivent dans une base Postgres (Supabase) : trois tables, les
boutiques, les territoires, et les livraisons qui relient les deux avec un
statut (confirmé par source, déclaré par la boutique, ou exclu).

Le site ne lit que des données publiques. Aucune clé secrète n'est dans ce dépôt.

## Règle de classement

Le classement repose sur la livraison confirmée par une source et sur les avis
des utilisateurs. Jamais sur une rémunération.

## Le robot

`robot/inspecte.py` lit un site marchand et rapporte ce qu'il a vu :
plateforme, URL de recherche interne, mentions de livraison outre-mer
(avec la phrase exacte, la page source et la date), facturation hors TVA,
vocabulaire du catalogue, courriel de contact, programme d'affiliation.

Il ne conclut jamais seul : chaque boutique sort en `exclu`,
`a_verifier` ou `aucune_mention`. Le passage en « confirmé » dans la base
se fait après relecture.

Lancement : onglet Actions → « Robot — inspection des boutiques » → Run workflow.
Le rapport `resultats.json` est déposé en artefact du run.

## Découverte de boutiques (branche `decouverte-boutiques`)

- `robot/decouvre.py` : requêtes SerpApi multilingues → vérification par boutique et par destination → table `decouvertes` (jamais directement l'annuaire).
- `functions/api/admin.js` + `admin-decouverte.js` : onglet « Découverte de boutiques » de l'administration (jeton `ADMIN_TOKEN`).
- `migrations/2026-12-10-decouverte.sql` (additive) et `…-retour.sql` (retour arrière).
- Tests : `python3 -m unittest tests.test_decouvre` et `node tests/test_admin_api.mjs`.
