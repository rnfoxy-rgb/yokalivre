-- Retour arrière du lot 1 (à lancer seulement si besoin)
UPDATE livraisons SET statut = 'declare', libelle = NULL, note = NULL, preuve_url = NULL
 WHERE boutique_id = 54 AND territoire_id IN (8, 9);
DELETE FROM livraisons WHERE (boutique_id = 12 AND territoire_id IN (1, 2, 8, 9)) OR (boutique_id = 17 AND territoire_id = 8);
ALTER TABLE livraisons DROP COLUMN IF EXISTS libelle, DROP COLUMN IF EXISTS note, DROP COLUMN IF EXISTS preuve_url;
