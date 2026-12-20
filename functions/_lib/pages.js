// Pages par territoire et par univers, générées à la demande avec les données
// publiques de la base (les mêmes que le site). Rien n'est écrit en base.
const API = 'https://mhjwzcftxcbkgoclxvtp.supabase.co/rest/v1';
const CLE = 'sb_publishable_DafJ7MQeazZQct5PrYRnSA_dS9inKZz';
const SITE = 'https://yokalivre.fr';
const SEUIL_INDEX = 3; // en dessous, la page existe mais Google n'est pas invité à l'indexer

export const SLUGS = {
  'Martinique': 'martinique', 'Guadeloupe': 'guadeloupe', 'Guyane': 'guyane',
  'La Réunion': 'reunion', 'Mayotte': 'mayotte', 'Saint-Martin': 'saint-martin',
  'Saint-Barthélemy': 'saint-barthelemy', 'Saint-Pierre-et-Miquelon': 'saint-pierre-et-miquelon',
  'Polynésie française': 'polynesie-francaise', 'Nouvelle-Calédonie': 'nouvelle-caledonie',
  'Wallis-et-Futuna': 'wallis-et-futuna'
};
const EN = new Set(['Martinique', 'Guadeloupe', 'Guyane', 'Polynésie française', 'Nouvelle-Calédonie']);
export const lieu = nom => (EN.has(nom) ? 'en ' : 'à ') + nom;

export const slug = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
  .replace(/&/g, ' ').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
export const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

async function lire(chemin) {
  const r = await fetch(API + chemin, { headers: { apikey: CLE, Authorization: 'Bearer ' + CLE } });
  if (!r.ok) throw new Error('Base injoignable (' + r.status + ')');
  return r.json();
}

let CACHE = null, CACHE_A = 0;
export async function charger(lecteur = lire) {
  if (CACHE && Date.now() - CACHE_A < 10 * 60 * 1000) return CACHE;
  const [terr, bout, livr] = await Promise.all([
    lecteur('/territoires?select=id,nom&order=id'),
    lecteur('/boutiques?select=*&order=nom'),
    lecteur('/livraisons?select=boutique_id,territoire_id,statut')
  ]);
  const parBoutique = new Map();
  for (const l of livr) {
    if (!parBoutique.has(l.boutique_id)) parBoutique.set(l.boutique_id, []);
    parBoutique.get(l.boutique_id).push(l);
  }
  // Même règle que le site : une boutique en panne à 3 contrôles de suite n'est pas affichée.
  const boutiques = bout.filter(b => !((b.lien_echecs || 0) >= 3))
    .map(b => ({ ...b, livraisons: parBoutique.get(b.id) || [] }));
  const territoires = terr.map(t => ({ ...t, slug: SLUGS[t.nom] || slug(t.nom) }));
  CACHE = { territoires, boutiques }; CACHE_A = Date.now();
  return CACHE;
}

const categories = b => Array.isArray(b.categories) ? b.categories
  : String(b.categories || '').split(/[,;|]/).map(s => s.trim()).filter(Boolean);

export function confirmees(data, terr) {
  return data.boutiques.filter(b => b.livraisons.some(l => l.territoire_id === terr.id && l.statut === 'confirme'));
}
export function univers(liste) {
  const m = new Map();
  for (const b of liste) for (const c of categories(b)) {
    const s = slug(c); if (!s) continue;
    if (!m.has(s)) m.set(s, { slug: s, nom: c, boutiques: [] });
    m.get(s).boutiques.push(b);
  }
  return [...m.values()].sort((a, b) => b.boutiques.length - a.boutiques.length || a.nom.localeCompare(b.nom, 'fr'));
}

const VIDES = /^(—|-|non (precise|précisé|annonce|annoncé|communique|communiqué|indique|indiqué)|inconnu|n\/a|nc)$/i;
const dit = v => v && !VIDES.test(String(v).trim());
const dateFr = d => String(d).split('-').reverse().join('/');
const urlSure = u => /^https?:\/\//i.test(u || '') ? u : '';

function fiche(b) {
  const conds = [];
  if (dit(b.delai)) conds.push('Délai : ' + b.delai);
  if (dit(b.frais)) conds.push('Frais de port : ' + b.frais);
  if (dit(b.gratuit_des)) conds.push('Gratuit dès ' + b.gratuit_des);
  if (dit(b.transporteur)) conds.push('Transporteur : ' + b.transporteur);
  const cats = categories(b);
  const source = urlSure(b.source) && !((b.source_echecs || 0) >= 2)
    ? `<a href="${esc(urlSure(b.source))}" target="_blank" rel="noopener noreferrer">Voir la source</a>${b.verifie_le ? ` <span class="note">lue le ${esc(dateFr(b.verifie_le))}</span>` : ''}` : '';
  const site = urlSure(b.url);
  return `<div class="fiche-p">
  <h3>${site ? `<a href="${esc(site)}" target="_blank" rel="noopener noreferrer">${esc(b.nom)}</a>` : esc(b.nom)}</h3>
  <p class="etiquettes"><span class="badge">Livraison confirmée</span> <span class="badge type">${b.type === 'spécialisée' ? 'spécialisée' : 'grande enseigne'}</span>${b.hors_tva ? ' <span class="badge eco">facturé hors TVA</span>' : ''}</p>
  ${cats.length ? `<p class="univers-fiche">${esc(cats.join(' · '))}</p>` : ''}
  ${conds.length ? `<p class="conditions">${esc(conds.join(' · '))}</p>` : ''}
  ${source ? `<p class="ligne-source">${source}</p>` : ''}
  ${site ? `<p><a class="primaire" href="${esc(site)}" target="_blank" rel="noopener noreferrer">Voir la boutique</a></p>` : ''}
</div>`;
}

function gabarit({ titre, description, chemin, h1, intro, corps, ariane, noindex, pied }) {
  const data_pied = pied;
  const canonique = SITE + chemin;
  const jsonld = {
    '@context': 'https://schema.org', '@type': 'BreadcrumbList',
    itemListElement: ariane.map((a, i) => ({ '@type': 'ListItem', position: i + 1, name: a[0], item: SITE + a[1] }))
  };
  return `<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(titre)}</title>
<meta name="description" content="${esc(description)}">
${noindex ? '<meta name="robots" content="noindex, follow">\n' : ''}<link rel="canonical" href="${esc(canonique)}">
<meta property="og:title" content="${esc(titre)}">
<meta property="og:description" content="${esc(description)}">
<meta property="og:url" content="${esc(canonique)}">
<meta property="og:type" content="website">
<meta property="og:image" content="${SITE}/og-entete.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="/theme.css">
<link rel="stylesheet" href="/polices.css">
<link rel="stylesheet" href="/style.css?v=20261209m">
<link rel="stylesheet" href="/pages.css?v=2">
<script type="application/ld+json">${JSON.stringify(jsonld).replace(/</g, '\\u003c')}</script>
</head>
<body>
<header>
  <div class="entete entete-page">
    <div class="texte">
      <b class="promesse">Acheter ailleurs pour payer moins cher</b>
      <a class="brand" href="/" aria-label="Yokalivré — accueil">Yoka<span>livr<i>é</i></span></a>
    </div>
  </div>
</header>
<section class="page-texte">
  <nav class="fil" aria-label="Fil d'Ariane">${ariane.map((a, i) => i < ariane.length - 1 ? `<a href="${esc(a[1])}">${esc(a[0])}</a>` : `<span>${esc(a[0])}</span>`).join(' › ')}</nav>
  <h1>${esc(h1)}</h1>
  ${intro}
  ${corps}
</section>
<footer>
  <nav class="pied-territoires" aria-label="Boutiques par territoire"><b>Boutiques qui livrent :</b> ${data_pied}</nav>
  <div>Chaque condition de livraison affichée vient de la boutique elle-même, avec le lien de la page et la date de lecture. · <a href="/livraison-dom">Livraison DOM-TOM</a> · <a href="/a-propos">À propos</a> · <a href="/?proposer=1">Proposer un site</a></div>
</footer>
</body>
</html>`;
}

const piedTerritoires = data => '<ul class="pied-liste">' + data.territoires.map(t => `<li><a href="/${esc(t.slug)}">${esc(t.nom)}</a></li>`).join('') + '</ul>';


export const LIMITE_FICHES = 12, LIMITE_UNIVERS = 8;
function blocFiches(liste) {
  if (liste.length <= LIMITE_FICHES) return `<div class="liste-p">${liste.map(fiche).join('\n')}</div>`;
  const reste = liste.slice(LIMITE_FICHES);
  return `<div class="liste-p">${liste.slice(0, LIMITE_FICHES).map(fiche).join('\n')}</div>
  <details class="plus"><summary>Voir les ${reste.length} autres boutiques</summary><div class="liste-p">${reste.map(fiche).join('\n')}</div></details>`;
}
function blocUnivers(unis, terr) {
  const li = u => `<li><a href="/${esc(terr.slug)}/${esc(u.slug)}">${esc(u.nom)}</a> <span class="note">(${u.boutiques.length})</span></li>`;
  if (unis.length <= LIMITE_UNIVERS) return `<ul class="univers-liste">${unis.map(li).join('')}</ul>`;
  return `<ul class="univers-liste">${unis.slice(0, LIMITE_UNIVERS).map(li).join('')}</ul>
  <details class="plus"><summary>Voir tous les univers (${unis.length})</summary><ul class="univers-liste">${unis.slice(LIMITE_UNIVERS).map(li).join('')}</ul></details>`;
}

export function pageTerritoire(data, terrSlug) {
  const terr = data.territoires.find(t => t.slug === terrSlug);
  if (!terr) return null;
  const liste = confirmees(data, terr);
  const unis = univers(liste);
  const n = liste.length;
  const ou = lieu(terr.nom);
  const intro = n
    ? `<p class="chapeau">${n} boutique${n > 1 ? 's' : ''} en ligne ${n > 1 ? 'livrent' : 'livre'} ${esc(ou)}, d'après les conditions relevées sur leurs propres sites. Chaque fiche renvoie à la page officielle qui l'atteste, avec la date de lecture. Le classement ne dépend d'aucune rémunération.</p>
  <p><a class="primaire" href="/?d=${esc(terr.slug)}">Chercher un article ${esc(ou)}</a></p>`
    : `<p class="chapeau">Aucune boutique n'est encore confirmée ${esc(ou)}. Le site s'enrichit chaque jour : <a href="/">cherchez un article</a> ou proposez une boutique que vous connaissez.</p>`;
  const blocU = unis.length ? `<h2>Choisir un univers ${esc(ou)}</h2>${blocUnivers(unis, terr)}` : '';
  const corps = `${blocU}
  ${n ? `<h2>Les boutiques qui livrent ${esc(ou)}</h2>${blocFiches(liste)}` : ''}`;
  return gabarit({
    titre: `Boutiques qui livrent ${ou} — Yokalivré`,
    description: n ? `${n} boutiques en ligne qui livrent ${ou}, avec la page officielle qui l'atteste et la date de vérification.`
      : `Les boutiques en ligne qui livrent ${ou} : conditions vérifiées sur les sites des marchands.`,
    chemin: '/' + terr.slug, h1: `Boutiques qui livrent ${ou}`, intro, corps,
    ariane: [['Accueil', '/'], [`Livraison ${ou}`, '/' + terr.slug]],
    noindex: n < SEUIL_INDEX, pied: piedTerritoires(data)
  });
}

export function pageUnivers(data, terrSlug, univSlug) {
  const terr = data.territoires.find(t => t.slug === terrSlug);
  if (!terr) return null;
  const u = univers(confirmees(data, terr)).find(x => x.slug === univSlug);
  if (!u) return null;
  const ou = lieu(terr.nom), n = u.boutiques.length;
  const intro = `<p class="chapeau">${n} boutique${n > 1 ? 's' : ''} du rayon « ${esc(u.nom)} » ${n > 1 ? 'livrent' : 'livre'} ${esc(ou)}, d'après les conditions relevées sur leurs propres sites.</p>
  <p><a class="primaire" href="/?d=${esc(terr.slug)}&amp;u=${esc(u.slug)}">Chercher dans ce rayon</a></p>`;
  const corps = `${blocFiches(u.boutiques)}
  <p><a href="/${esc(terr.slug)}">← Toutes les boutiques qui livrent ${esc(ou)}</a></p>`;
  return gabarit({
    titre: `${u.nom} : boutiques qui livrent ${ou} — Yokalivré`,
    description: `${n} boutiques « ${u.nom} » qui livrent ${ou}, avec la page officielle qui l'atteste et la date de vérification.`,
    chemin: `/${terr.slug}/${u.slug}`, h1: `${u.nom} : boutiques qui livrent ${ou}`, intro, corps,
    ariane: [['Accueil', '/'], [`Livraison ${ou}`, '/' + terr.slug], [u.nom, `/${terr.slug}/${u.slug}`]],
    noindex: n < SEUIL_INDEX, pied: piedTerritoires(data)
  });
}

export function pageLivraisonDom(data) {
  const parTerr = data.territoires.map(t => ({ t, n: confirmees(data, t).length }));
  const enLigne = data.boutiques.filter(b => b.livraisons.some(l => l.statut === 'confirme'));
  const unisTous = univers(enLigne).slice(0, 12);
  const liTerr = parTerr.map(({ t, n }) =>
    `<li><a href="/${esc(t.slug)}">Livraison ${esc(lieu(t.nom))}</a> <span class="note">(${n} boutique${n > 1 ? 's' : ''} confirmée${n > 1 ? 's' : ''})</span></li>`).join('');
  const liUnis = unisTous.map(u => `<li><a href="/?u=${esc(u.slug)}">${esc(u.nom)}</a> <span class="note">(${u.boutiques.length})</span></li>`).join('');
  const intro = `<p class="chapeau">Beaucoup de boutiques en ligne ne livrent pas les DOM-TOM, ou le font à un tarif qui efface l'économie. Yokalivré relève à l'avance leurs conditions de livraison : ${enLigne.length} boutiques ont une livraison outre-mer confirmée par une page officielle, avec la date de lecture.</p>
  <p><a class="primaire" href="/">Chercher un article</a></p>`;
  const corps = `<h2>Choisir son territoire</h2>
  <ul class="univers-liste">${liTerr}</ul>
  ${liUnis ? `<h2>Choisir un univers</h2><ul class="univers-liste">${liUnis}</ul>` : ''}
  <h2>À savoir avant de commander</h2>
  <ul class="points">
    <li>L'octroi de mer et la TVA locale peuvent s'ajouter à l'arrivée : le prix affiché par la boutique n'est pas toujours le prix final.</li>
    <li>Certaines boutiques facturent hors TVA pour l'outre-mer : la fiche l'indique par la pastille « facturé hors TVA ».</li>
    <li>Certains produits sont souvent refusés par avion ou par la poste, par exemple les batteries au lithium et les aérosols : la restriction est notée sur la fiche quand la boutique la précise.</li>
    <li>Une boutique peut livrer un territoire et pas un autre. Vérifiez toujours le territoire exact sur la fiche.</li>
  </ul>
  <h2>Comment Yokalivré vérifie</h2>
  <p class="chapeau">Chaque fiche renvoie à la page de la boutique qui atteste la livraison, avec la date de lecture. Le classement ne dépend d'aucune rémunération. <a href="/a-propos">En savoir plus sur Yokalivré</a>.</p>`;
  return gabarit({
    titre: 'Livraison DOM-TOM : les boutiques en ligne qui livrent l\'outre-mer — Yokalivré',
    description: `${enLigne.length} boutiques en ligne qui livrent les DOM-TOM : Martinique, Guadeloupe, Guyane, Réunion, Mayotte et autres territoires. Conditions vérifiées sur les sites des marchands.`,
    chemin: '/livraison-dom', h1: 'Livraison DOM-TOM : quelles boutiques livrent chez nous ?', intro, corps,
    ariane: [['Accueil', '/'], ['Livraison DOM-TOM', '/livraison-dom']],
    noindex: false, pied: piedTerritoires(data)
  });
}

export function sitemap(data) {
  const urls = [['/', 1.0], ['/livraison-dom', 0.9], ['/a-propos', 0.5]];
  for (const t of data.territoires) {
    const liste = confirmees(data, t);
    if (liste.length >= SEUIL_INDEX) urls.push(['/' + t.slug, 0.9]);
    for (const u of univers(liste)) if (u.boutiques.length >= SEUIL_INDEX) urls.push([`/${t.slug}/${u.slug}`, 0.7]);
  }
  const jour = new Date().toISOString().slice(0, 10);
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls.map(([u, p]) => `  <url><loc>${SITE}${u}</loc><lastmod>${jour}</lastmod><priority>${p.toFixed(1)}</priority></url>`).join('\n')}
</urlset>
`;
}

export const reponseHtml = (html, statut = 200) => new Response(html, {
  status: statut,
  headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'public, max-age=300, s-maxage=3600' }
});
