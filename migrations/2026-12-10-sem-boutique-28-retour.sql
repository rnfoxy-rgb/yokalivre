-- Retour arrière de la fiche n° 28 : restaure les valeurs d'avant la correction.
-- NON LANCÉ.
-- Garde-fou : ne restaure que si TOUS les champs ont encore les valeurs écrites par la correction.
-- Si le robot a mis la fiche à jour depuis (état du lien, compteurs, date de contrôle), 0 ligne est modifiée
-- et ses mises à jour sont préservées.

UPDATE boutiques SET
  url            = 'https://www.semboutique.fr',
  source         = 'https://www.semboutique.fr/tarifs-de-livraison',
  lien_etat      = 'panne',
  lien_echecs    = 3,
  source_echecs  = 2,
  lien_controle  = '2026-12-09',
  avertissement  = 'Le site ne s’ouvre plus : erreur de certificat de sécurité (constaté le 08/12/2026).'
WHERE id = 28
  AND url           = 'https://www.semboutique.com/'
  AND source        = 'https://www.semboutique.com/tarifs-de-livraison'
  AND lien_etat     = 'ok'
  AND lien_echecs   = 0
  AND source_echecs = 0
  AND lien_controle = '2026-12-10'
  AND avertissement IS NULL
RETURNING id, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement;

SELECT id, nom, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement
FROM boutiques WHERE id = 28;
