-- Lot 1 de corrections (10/12/2026) — À LANCER SEULEMENT APRÈS VALIDATION DE ROMAIN, dans l'éditeur SQL Supabase.
-- 1) Colonnes facultatives (ajout pur : les fiches existantes ne changent pas)
ALTER TABLE livraisons ADD COLUMN IF NOT EXISTS libelle text;
ALTER TABLE livraisons ADD COLUMN IF NOT EXISTS note text;
ALTER TABLE livraisons ADD COLUMN IF NOT EXISTS preuve_url text;

-- 2) DTM Parts (id 54) : « déclarée » -> « confirmée » pour 2 lignes précises (Polynésie 8, Nouvelle-Calédonie 9)
UPDATE livraisons
   SET statut = 'confirme',
       libelle = 'Livraison confirmée pour les références CTS Turbo',
       note = 'La page CTS Turbo de la boutique nomme ce territoire ; cette preuve ne couvre pas les autres références.',
       preuve_url = 'https://www.dtmparts.com/cts-turbo-m62217.html'
 WHERE boutique_id = 54 AND territoire_id IN (8, 9) AND statut = 'declare';   -- attendu : 2 lignes

-- 3) Cinq ajouts (jamais d'écrasement : ne s'ajoute que si la ligne n'existe pas)
INSERT INTO livraisons (boutique_id, territoire_id, statut, note, preuve_url)
SELECT v.b, v.t, 'confirme', v.n, v.u
  FROM (VALUES
    (12, 1, 'Page de livraison iHerb propre à cette destination. Conditions exactes à vérifier au panier.', 'https://fr.iherb.com/shipping/gp'),
    (12, 2, 'Page de livraison iHerb propre à cette destination. Conditions exactes à vérifier au panier.', 'https://fr.iherb.com/shipping/gf'),
    (12, 8, 'Page de livraison iHerb propre à cette destination. Conditions exactes à vérifier au panier.', 'https://fr.iherb.com/shipping/pf'),
    (12, 9, 'Page de livraison iHerb propre à cette destination. Conditions exactes à vérifier au panier.', 'https://fr.iherb.com/shipping/nc'),
    (17, 8, 'Pare-chocs et kits carrosserie : desserte plus restreinte (Martinique, Guadeloupe, Guyane et La Réunion seulement).', 'https://yakaequiper.zendesk.com/hc/fr/articles/115002549731--Livraison-vers-les-DOM-TOM')
  ) AS v(b, t, n, u)
 WHERE NOT EXISTS (SELECT 1 FROM livraisons l WHERE l.boutique_id = v.b AND l.territoire_id = v.t);   -- attendu : 5 lignes

-- Contrôle
SELECT boutique_id, territoire_id, statut FROM livraisons
 WHERE (boutique_id = 54 AND territoire_id IN (8, 9)) OR (boutique_id = 12 AND territoire_id IN (1, 2, 8, 9)) OR (boutique_id = 17 AND territoire_id = 8)
 ORDER BY boutique_id, territoire_id;
