-- Fiche n° 28 (SEM Boutique) : réaffichage avec les adresses en .com. Validé par Romain le 10/12/2026.
-- NON LANCÉ. À exécuter dans l'éditeur SQL Supabase seulement sur son accord d'exécution.
-- Garde-fou : ne change la ligne que si TOUS les champs concernés ont encore les valeurs relevées en base.

-- 1. AVANT
SELECT id, nom, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement
FROM boutiques WHERE id = 28;

-- 2. CHANGEMENT (attendu : 1 ligne ; 0 ligne = un champ a changé depuis le relevé, rien n'est écrit)
UPDATE boutiques SET
  url            = 'https://www.semboutique.com/',
  source         = 'https://www.semboutique.com/tarifs-de-livraison',
  lien_etat      = 'ok',
  lien_echecs    = 0,
  source_echecs  = 0,
  lien_controle  = '2026-12-10',
  avertissement  = NULL
WHERE id = 28
  AND url           = 'https://www.semboutique.fr'
  AND source        = 'https://www.semboutique.fr/tarifs-de-livraison'
  AND lien_etat     = 'panne'
  AND lien_echecs   = 3
  AND source_echecs = 2
  AND lien_controle = '2026-12-09'
  AND avertissement = 'Le site ne s’ouvre plus : erreur de certificat de sécurité (constaté le 08/12/2026).'
RETURNING id, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement;

-- 3. APRÈS
SELECT id, nom, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement
FROM boutiques WHERE id = 28;
