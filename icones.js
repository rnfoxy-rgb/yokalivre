/* Yokalivré — pictogrammes.
   Dessinés par ChatGPT, livrés le 08/12/2026. Chaque icône tient
   dans une grille de 24 × 24 et n'a aucune couleur en dur : elle
   prend celle du texte autour d'elle (currentColor).
   Pour en ajouter une, déposer son contenu ici sous un nom court. */
const ICONES = {
  'boutique-locale':
    '<path d="M4 10v10h12v-6M3 5h14l1.5 5H1.5zM7 20v-6h5v6"/><path d="M21 7a2.5 2.5 0 0 0-5 0c0 2 2.5 4 2.5 4S21 9 21 7z"/><circle cx="18.5" cy="7" r=".5"/>',
  'boutique-specialisee':
    '<path d="M3 10v10h18V10M2 5h20l-1.5 5h-17zM9 20v-6h6v6"/><path d="m12 6.3.4 1.2h1.3l-1 .8.4 1.2-1.1-.7-1.1.7.4-1.2-1-.8h1.3z"/>',
  'delai':
    '<circle cx="12" cy="12" r="9"/><path d="M12 6.5V12l3.5 2"/>',
  'destination':
    '<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0z"/><circle cx="12" cy="10" r="2.3"/>',
  'frais-de-port':
    '<path d="M3 5.5h12v13H3zM3 9.5h12M9 9.5v9"/><circle cx="18" cy="17" r="3"/><path d="M18 15.8v2.4"/>',
  'hors-taxe':
    '<circle cx="12" cy="12" r="9"/><circle cx="8.5" cy="8.5" r="1"/><circle cx="15.5" cy="15.5" r="1"/><path d="M8 16 16 8M3.8 3.8l16.4 16.4"/>',
  'livraison-confirmee':
    '<path d="M4 8.5 12 4l8 4.5v8L12 21l-8-4.5z"/><path d="M4 8.5 12 13l8-4.5M12 13v8"/><path d="m15.3 14.8 1.3 1.3 2.4-2.7"/>',
  'livraison-declaree':
    '<path d="M3.5 5.5h17v11h-7l-4 3v-3h-6z"/><path d="M9.5 9.5a2.5 2.5 0 0 1 4.7 1.2c0 1.4-2.2 1.7-2.2 3"/><path d="M12 15.3h.01"/>',
  'ne-livre-pas':
    '<path d="M3 8h11v9H3zM14 11h3l3 3v3h-6"/><circle cx="6.5" cy="18" r="1.5"/><circle cx="17.5" cy="18" r="1.5"/><path d="M3 3 21 21"/>',
  'recherche':
    '<circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 5 5"/>',
  'source-verifiee':
    '<path d="M5 2.5h10l4 4V21H5zM15 2.5v4h4"/><path d="M8 11h5M8 14h4m-4 3 2 2 5-5"/>',
  'transporteur':
    '<path d="M2.5 6.5h12v11h-12zM14.5 10h3.5l3 3.5v4h-6.5"/><circle cx="6" cy="18" r="1.5"/><circle cx="18" cy="18" r="1.5"/>',
  /* Ajoutée ici, pas livrée par ChatGPT : la flèche des boutons. */
  'fleche':
    '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
};
