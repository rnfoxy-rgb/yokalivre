-- Fiche n° 28 (SEM Boutique) : réaffichage avec les adresses en .com.
-- NON LANCÉ. À exécuter dans l'éditeur SQL Supabase seulement après validation de Romain.
-- Une seule fiche (id = 28). Garde-fou : ne change rien si la fiche n'est plus dans l'état d'avant.

-- 1. AVANT (à noter)
SELECT id, nom, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement
FROM boutiques WHERE id = 28;

-- 2. CHANGEMENT (attendu : 1 ligne)
UPDATE boutiques SET
  url            = 'https://www.semboutique.com/',
  source         = 'https://www.semboutique.com/tarifs-de-livraison',
  lien_etat      = 'ok',
  lien_echecs    = 0,
  source_echecs  = 0,
  lien_controle  = '2026-12-10',
  avertissement  = NULL
WHERE id = 28
  AND url = 'https://www.semboutique.fr'
  AND lien_echecs = 3;

-- 3. APRÈS (contrôle)
SELECT id, nom, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement
FROM boutiques WHERE id = 28;
