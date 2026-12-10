-- Retour arrière du chargement des six fiches (supprime SEULEMENT ces six adresses et leurs lignes de livraison)
BEGIN;
DELETE FROM livraisons WHERE boutique_id IN (SELECT id FROM boutiques WHERE url IN ('https://www.beautydistribution.fr', 'https://www.1001senteurs972.com', 'https://mrbricolage-martinique.fr', 'https://phonexpress972.com', 'https://www.pieces-auto-services.com', 'https://www.am-cosmetiques.com'));
DELETE FROM boutiques WHERE url IN ('https://www.beautydistribution.fr', 'https://www.1001senteurs972.com', 'https://mrbricolage-martinique.fr', 'https://phonexpress972.com', 'https://www.pieces-auto-services.com', 'https://www.am-cosmetiques.com');
COMMIT;
