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

// APERÇU : six nouvelles fiches pour la Martinique (lot « tous secteurs » du 10/12/2026). Ids provisoires 9001-9006 :
// rien n'est écrit en base, ces fiches n'existent que sur cette adresse *.pages.dev.
window.APERCU_NOUVELLES_BOUTIQUES = [
  { id: 9001, nom: 'Beauty Distribution', url: 'https://www.beautydistribution.fr', pays: 'France', type: 'spécialisée',
    categories: ['Beauté'], mots_cles: 'onglerie ongles gel uv led vernis semi-permanent maquillage nail art capsules kits professionnels',
    source: 'https://www.beautydistribution.fr/pages/faq', verifie_le: '2026-12-10',
    delai: '5 à 22 jours ouvrables après 1 à 2 jours de préparation (indicatif)', gratuit_des: '59 € d’achat, après réductions',
    taxes: 'TVA à l’importation et octroi de mer possibles à l’arrivée, selon le colis', hors_tva: false, exclu: false, sur_place: false,
    livraisons: [{ territoire_id: 0, statut: 'confirme',
      note: 'Livre en Martinique et en Guadeloupe. Des frais, taxes ou frais de dossier du transporteur peuvent être réclamés à l’arrivée.',
      preuve_url: 'https://www.beautydistribution.fr/pages/faq' }] },
  { id: 9002, nom: '1001 Senteurs', url: 'https://www.1001senteurs972.com', pays: 'Martinique', type: 'spécialisée',
    categories: ['Beauté'], mots_cles: 'savons savon de soin parfum brumes baumes gels douche chantilly atelier bon cadeau fabriqué en martinique',
    source: 'https://www.1001senteurs972.com/exp%C3%A9dition-douanes', verifie_le: '2026-12-10',
    frais: '12 € (colis de moins de 2 kg) · 15 € (de 2 à 5 kg)', taxes: 'TVA 8,5 % + octroi de mer (OM et OMR) en Martinique',
    hors_tva: false, exclu: false, sur_place: true,
    livraisons: [{ territoire_id: 0, statut: 'confirme',
      note: 'Tarif de livraison en Martinique selon le poids : moins de 2 kg, 12 € ; de 2 à 5 kg, 15 €.',
      preuve_url: 'https://www.1001senteurs972.com/exp%C3%A9dition-douanes' }] },
  { id: 9003, nom: 'Mr.Bricolage Martinique', url: 'https://mrbricolage-martinique.fr', pays: 'Martinique', type: 'grande enseigne',
    categories: ['Outillage', 'Jardin'], mots_cles: 'bricolage décoration jardin aménagement outillage quincaillerie',
    source: 'https://mrbricolage-martinique.fr/conditions-generales-de-vente/', verifie_le: '2026-12-10',
    frais: 'Payants, selon la zone de livraison (affichés avant validation de la commande)', hors_tva: false, exclu: false, sur_place: true,
    livraisons: [{ territoire_id: 0, statut: 'confirme',
      note: 'Livraison réservée à la Martinique. Le livreur dépose en bas de l’immeuble ou à l’entrée de la maison ; l’accès doit être possible pour un camion.',
      preuve_url: 'https://mrbricolage-martinique.fr/conditions-generales-de-vente/' }] },
  { id: 9004, nom: 'Phone Express', url: 'https://phonexpress972.com', pays: 'Martinique', type: 'spécialisée',
    categories: ['Téléphonie', 'Informatique'], mots_cles: 'téléphones reconditionnés neufs coques accessoires réparation iphone samsung tablettes macbook apple watch',
    source: 'https://phonexpress972.com/conditions-generales-de-vente/', verifie_le: '2026-12-10',
    delai: '24 à 48 h ouvrées après préparation', frais: '9 € pour un envoi à domicile en Martinique', transporteur: 'Colissimo',
    hors_tva: false, exclu: false, sur_place: true,
    livraisons: [{ territoire_id: 0, statut: 'confirme',
      note: 'Livraison à une adresse de résidence en Martinique ; pas de livraison à un hôtel, un camping ou une boîte postale.',
      preuve_url: 'https://phonexpress972.com/conditions-generales-de-vente/' }] },
  { id: 9005, nom: 'Pièces Auto Services', url: 'https://www.pieces-auto-services.com', pays: 'Allemagne', type: 'spécialisée',
    categories: ['Auto'], mots_cles: 'pièces carrosserie auto neuves pare-chocs ailes capots portières optiques',
    source: 'https://www.pieces-auto-services.com/content/1-livraison', verifie_le: '2026-12-10',
    frais: 'Calculés selon le poids et le volume, affichés au panier', transporteur: 'Colissimo vers l’Outre-Mer',
    taxes: 'Droits de douane, octroi de mer ou taxes locales possibles à la réception, à la charge du destinataire',
    hors_tva: false, exclu: false, sur_place: false,
    livraisons: [{ territoire_id: 0, statut: 'confirme',
      note: 'Livre en Outre-Mer, Martinique comprise. Capots, portières et pare-brise ne sont pas expédiés en Outre-Mer. Stock expédié depuis l’entrepôt partenaire en Allemagne.',
      preuve_url: 'https://www.pieces-auto-services.com/content/1-livraison' }] },
  { id: 9006, nom: 'AM-Cosmétiques', url: 'https://www.am-cosmetiques.com', pays: 'France', type: 'spécialisée',
    categories: ['Beauté'], mots_cles: 'maquillage petit prix bain douche savon soins parfums bougies encens diffuseurs coffrets bijoux perles',
    source: 'https://www.am-cosmetiques.com/Traitement-et-Livraison-pg-2.html', verifie_le: '2026-12-10',
    delai: '5 à 30 jours par voie postale, hors préparation', frais: 'Selon le poids du colis', hors_tva: false, exclu: false, sur_place: false,
    livraisons: [{ territoire_id: 0, statut: 'confirme',
      note: 'Expédie en outre-mer (DOM, zone « OM1 », Martinique comprise) par voie postale. Livraison gratuite réservée à la métropole, la Belgique et le Luxembourg.',
      preuve_url: 'https://www.am-cosmetiques.com/Traitement-et-Livraison-pg-2.html' }] }
];
