-- Chargement des six fiches Martinique (10/12/2026) — À LANCER SEULEMENT APRÈS LE « EXÉCUTE » DE ROMAIN, dans l'éditeur SQL Supabase.
-- Aucun changement de structure : seulement les colonnes qui existent déjà (boutiques.* et livraisons.boutique_id/territoire_id/statut).
-- Ne touche à aucune fiche existante ; une adresse déjà présente n'est pas réinsérée. Une seule transaction : tout ou rien.
BEGIN;

-- 1) Six boutiques (identifiants attribués par la base) — attendu : 6 lignes
INSERT INTO boutiques (nom, url, pays, type, categories, mots_cles, source, verifie_le, delai, frais, gratuit_des, transporteur, taxes, avertissement, hors_tva, exclu, sur_place)
SELECT v.* FROM (VALUES
  ('Beauty Distribution', 'https://www.beautydistribution.fr', 'France', 'spécialisée', ARRAY['Beauté']::text[], 'onglerie ongles gel uv led vernis semi-permanent maquillage nail art capsules kits professionnels', 'https://www.beautydistribution.fr/pages/livraison', DATE '2026-12-10', '5 à 22 jours ouvrables après 1 à 2 jours de préparation (indicatif)', 'Zone 1 (Antilles, Guyane, Réunion, Mayotte, Saint-Martin, Saint-Barthélemy, Saint-Pierre-et-Miquelon) dès 16 € · Zone 2 (Polynésie française, Nouvelle-Calédonie, Wallis-et-Futuna) dès 23,50 €, selon le poids et le service', '59 € d’achat, après réductions, selon les services et conditions de livraison affichés au panier', NULL, 'Droits, taxes locales ou frais de dédouanement possibles à l’arrivée (octroi de mer inclus), non pris en charge', NULL, false, false, false),
  ('1001 Senteurs', 'https://www.1001senteurs972.com', 'Martinique', 'spécialisée', ARRAY['Beauté']::text[], 'savons savon de soin parfum brumes baumes gels douche chantilly atelier bon cadeau fabriqué en martinique', 'https://www.1001senteurs972.com/exp%C3%A9dition-douanes', DATE '2026-12-10', NULL, 'Selon le poids : moins de 2 kg, 12 € · de 2 à 5 kg, 15 €', NULL, NULL, 'TVA 8,5 % + octroi de mer (OM et OMR) en Martinique', NULL, false, false, true),
  ('Mr.Bricolage Martinique', 'https://mrbricolage-martinique.fr', 'Martinique', 'grande enseigne', ARRAY['Outillage', 'Jardin']::text[], 'bricolage décoration jardin aménagement outillage quincaillerie', 'https://mrbricolage-martinique.fr/conditions-generales-de-vente/', DATE '2026-12-10', NULL, 'Payants, selon la zone de livraison (affichés avant validation de la commande)', NULL, NULL, NULL, 'Livraison réservée à la Martinique. Dépose en bas de l’immeuble ou à l’entrée de la maison ; accès possible pour un camion exigé.', false, false, true),
  ('Phone Express', 'https://phonexpress972.com', 'Martinique', 'spécialisée', ARRAY['Téléphonie', 'Informatique']::text[], 'téléphones reconditionnés neufs coques accessoires réparation iphone samsung tablettes macbook apple watch', 'https://phonexpress972.com/conditions-generales-de-vente/', DATE '2026-12-10', '24 à 48 h ouvrées après préparation', '9 € pour un envoi à domicile en Martinique', NULL, 'Colissimo', NULL, 'Livraison à une adresse de résidence en Martinique uniquement : pas de livraison à un hôtel, un camping ou une boîte postale.', false, false, true),
  ('Pièces Auto Services', 'https://www.pieces-auto-services.com', 'Allemagne', 'spécialisée', ARRAY['Auto']::text[], 'pièces carrosserie auto neuves pare-chocs ailes capots portières optiques', 'https://www.pieces-auto-services.com/content/1-livraison', DATE '2026-12-10', NULL, 'Calculés selon le poids et le volume, affichés au panier', NULL, 'Colissimo vers l’Outre-Mer', 'Droits de douane, octroi de mer ou taxes locales possibles à la réception, à la charge du destinataire', 'Capots, portières et pare-brise ne sont pas expédiés en Outre-Mer.', false, false, false),
  ('AM-Cosmétiques', 'https://www.am-cosmetiques.com', 'France', 'spécialisée', ARRAY['Beauté']::text[], 'maquillage petit prix bain douche savon soins parfums bougies encens diffuseurs coffrets bijoux perles', 'https://www.am-cosmetiques.com/Traitement-et-Livraison-pg-2.html', DATE '2026-12-10', '5 à 30 jours par voie postale, hors préparation (jusqu’à 60 jours en Polynésie française)', 'Selon le poids du colis', NULL, NULL, NULL, 'Livraison gratuite réservée à la métropole, la Belgique et le Luxembourg.', false, false, false)
) AS v(nom, url, pays, type, categories, mots_cles, source, verifie_le, delai, frais, gratuit_des, transporteur, taxes, avertissement, hors_tva, exclu, sur_place)
 WHERE NOT EXISTS (SELECT 1 FROM boutiques b WHERE b.url = v.url);

-- 2) Livraisons confirmées (retrouvent la boutique par son adresse) — attendu : 30 lignes
INSERT INTO livraisons (boutique_id, territoire_id, statut)
SELECT b.id, v.t, 'confirme'
  FROM (VALUES
  ('https://www.beautydistribution.fr', 0),
  ('https://www.beautydistribution.fr', 1),
  ('https://www.beautydistribution.fr', 2),
  ('https://www.beautydistribution.fr', 3),
  ('https://www.beautydistribution.fr', 4),
  ('https://www.beautydistribution.fr', 5),
  ('https://www.beautydistribution.fr', 6),
  ('https://www.beautydistribution.fr', 7),
  ('https://www.beautydistribution.fr', 8),
  ('https://www.beautydistribution.fr', 9),
  ('https://www.beautydistribution.fr', 10),
  ('https://www.1001senteurs972.com', 0),
  ('https://mrbricolage-martinique.fr', 0),
  ('https://phonexpress972.com', 0),
  ('https://www.pieces-auto-services.com', 0),
  ('https://www.pieces-auto-services.com', 1),
  ('https://www.pieces-auto-services.com', 2),
  ('https://www.pieces-auto-services.com', 3),
  ('https://www.pieces-auto-services.com', 4),
  ('https://www.am-cosmetiques.com', 0),
  ('https://www.am-cosmetiques.com', 1),
  ('https://www.am-cosmetiques.com', 2),
  ('https://www.am-cosmetiques.com', 3),
  ('https://www.am-cosmetiques.com', 4),
  ('https://www.am-cosmetiques.com', 5),
  ('https://www.am-cosmetiques.com', 6),
  ('https://www.am-cosmetiques.com', 7),
  ('https://www.am-cosmetiques.com', 8),
  ('https://www.am-cosmetiques.com', 9),
  ('https://www.am-cosmetiques.com', 10)
) AS v(site, t)
  JOIN boutiques b ON b.url = v.site
 WHERE NOT EXISTS (SELECT 1 FROM livraisons l WHERE l.boutique_id = b.id AND l.territoire_id = v.t);

-- Contrôle : 6 boutiques, 30 lignes au total
SELECT b.nom, count(l.*) AS lignes FROM boutiques b LEFT JOIN livraisons l ON l.boutique_id = b.id
 WHERE b.url IN ('https://www.beautydistribution.fr', 'https://www.1001senteurs972.com', 'https://mrbricolage-martinique.fr', 'https://phonexpress972.com', 'https://www.pieces-auto-services.com', 'https://www.am-cosmetiques.com') GROUP BY b.nom ORDER BY b.nom;

COMMIT;
