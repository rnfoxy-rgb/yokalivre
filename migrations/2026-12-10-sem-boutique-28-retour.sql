-- Retour arrière de la fiche n° 28 : restaure exactement les valeurs relevées le 10/12/2026 avant le changement.
-- NON LANCÉ.
UPDATE boutiques SET
  url            = 'https://www.semboutique.fr',
  source         = 'https://www.semboutique.fr/tarifs-de-livraison',
  lien_etat      = 'panne',
  lien_echecs    = 3,
  source_echecs  = 2,
  lien_controle  = '2026-12-09',
  avertissement  = 'Le site ne s’ouvre plus : erreur de certificat de sécurité (constaté le 08/12/2026).'
WHERE id = 28;

SELECT id, nom, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement
FROM boutiques WHERE id = 28;
