-- Retour arrière de la fiche n° 28. MANUEL : jamais lancé par un déploiement ni par le robot.
-- Restaure les valeurs d'avant la correction uniquement si les 7 champs ont encore les valeurs écrites par la correction
-- (sinon le robot est repassé : 0 ligne, erreur, rien d'écrit, ses mises à jour sont préservées).
-- Dans ce cas : relire la fiche et préparer une correction ciblée à partir de son état du moment.

DO $$
DECLARE n integer;
BEGIN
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
    AND avertissement IS NULL;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN
    RAISE EXCEPTION 'Retour arrière fiche 28 : % ligne(s) modifiée(s) au lieu d''une seule. Annulé, rien n''est écrit. Relire la fiche 28.', n;
  END IF;
END $$;

SELECT id, nom, url, source, lien_etat, lien_echecs, source_echecs, lien_controle, avertissement
FROM boutiques WHERE id = 28;
