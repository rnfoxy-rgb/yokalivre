// APERÇU : corrections du lot 1 proposées par le tableau « yokalivre apercu par territoire ».
// Ce fichier n'est lu que sur une adresse *.pages.dev. Il n'écrit rien en base.
window.APERCU_CORRECTIONS = [
  { boutique_id: 54, territoire_id: 8, statut: 'confirme', libelle: 'Livraison confirmée pour les références CTS Turbo',
    note: 'La page CTS Turbo de la boutique nomme ce territoire ; cette preuve ne couvre pas les autres références.',
    preuve_url: 'https://www.dtmparts.com/cts-turbo-m62217.html' },
  { boutique_id: 54, territoire_id: 9, statut: 'confirme', libelle: 'Livraison confirmée pour les références CTS Turbo',
    note: 'La page CTS Turbo de la boutique nomme ce territoire ; cette preuve ne couvre pas les autres références.',
    preuve_url: 'https://www.dtmparts.com/cts-turbo-m62217.html' },
  { boutique_id: 12, territoire_id: 1, statut: 'confirme',
    note: 'Page de livraison iHerb propre à cette destination. Conditions exactes à vérifier au panier.',
    preuve_url: 'https://fr.iherb.com/shipping/gp' },
  { boutique_id: 12, territoire_id: 2, statut: 'confirme',
    note: 'Page de livraison iHerb propre à cette destination. Conditions exactes à vérifier au panier.',
    preuve_url: 'https://fr.iherb.com/shipping/gf' },
  { boutique_id: 12, territoire_id: 8, statut: 'confirme',
    note: 'Page de livraison iHerb propre à cette destination. Conditions exactes à vérifier au panier.',
    preuve_url: 'https://fr.iherb.com/shipping/pf' },
  { boutique_id: 12, territoire_id: 9, statut: 'confirme',
    note: 'Page de livraison iHerb propre à cette destination. Conditions exactes à vérifier au panier.',
    preuve_url: 'https://fr.iherb.com/shipping/nc' },
  { boutique_id: 17, territoire_id: 8, statut: 'confirme',
    note: 'Pare-chocs et kits carrosserie : desserte plus restreinte (Martinique, Guadeloupe, Guyane et La Réunion seulement).',
    preuve_url: 'https://yakaequiper.zendesk.com/hc/fr/articles/115002549731--Livraison-vers-les-DOM-TOM' }
];

// Fiche n° 28 (SEM Boutique) : adresse et preuve passées en .com, contrôle HTTPS refait le 10/12/2026 (page tarifs : https, 200, certificat valide).
window.APERCU_BOUTIQUES = [
  { id: 28, url: 'https://www.semboutique.com', source: 'https://www.semboutique.com/tarifs-de-livraison',
    avertissement: null, lien_etat: 'ok', lien_echecs: 0, source_echecs: 0, lien_controle: '2026-12-10' }
];
