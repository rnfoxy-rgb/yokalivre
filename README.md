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
