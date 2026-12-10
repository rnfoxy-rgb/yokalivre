-- Fiche n° 28 (SEM Boutique) : réaffichage avec les adresses en .com. Validé par Romain le 10/12/2026.
-- MANUEL : jamais lancé par un déploiement ni par le robot. À coller dans l'éditeur SQL Supabase sur « exécute » de Romain.
-- Vise uniquement id = 28, exige les 7 champs inchangés, et ANNULE tout si le nombre de lignes modifiées n'est pas exactement 1.

-- 1. AVANT
SELECT id, nom, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement
FROM boutiques WHERE id = 28;

-- 2. CHANGEMENT (exactement 1 ligne, sinon erreur et rien d'écrit)
DO $$
DECLARE n integer;
BEGIN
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
    AND avertissement = 'Le site ne s’ouvre plus : erreur de certificat de sécurité (constaté le 08/12/2026).';
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN
    RAISE EXCEPTION 'Correction fiche 28 : % ligne(s) modifiée(s) au lieu d''une seule. Annulé, rien n''est écrit. Relire la fiche 28.', n;
  END IF;
END $$;

-- 3. APRÈS
SELECT id, nom, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement
FROM boutiques WHERE id = 28;
