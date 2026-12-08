// Yokalivré — interrogation de la base et moteur de recherche
const API = 'https://mhjwzcftxcbkgoclxvtp.supabase.co/rest/v1';
const CLE = 'sb_publishable_DafJ7MQeazZQct5PrYRnSA_dS9inKZz';

const q = document.getElementById('q');
const zone = document.getElementById('zone');
const categorie = document.getElementById('categorie');
const specialisees = document.getElementById('specialisees');
const resume = document.getElementById('resume');
const resultats = document.getElementById('resultats');

let BOUTIQUES = [], TERRITOIRES = [];

const propre = s => String(s || '').toLowerCase().normalize('NFD')
  .replace(/[̀-ͯ]/g, '').replace(/[-’']/g, ' ')
  .replace(/[^a-z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim();

async function lire(chemin) {
  const r = await fetch(API + chemin, { headers: { apikey: CLE, Authorization: 'Bearer ' + CLE } });
  if (!r.ok) throw new Error('Base injoignable (' + r.status + ')');
  return r.json();
}

function elt(tag, texte, klass) {
  const e = document.createElement(tag);
  if (texte !== undefined && texte !== null) e.textContent = texte;
  if (klass) e.className = klass;
  return e;
}

function statutVers(b, territoireId) {
  const l = b.livraisons.find(x => x.territoire_id === territoireId);
  return l ? l.statut : 'inconnu';
}

function pertinence(b, terme) {
  const mots = propre(terme).split(' ').filter(x => x.length > 2 && !STOP.has(x));
  if (!mots.length) return 1;
  const corpus = propre(b.nom + ' ' + (b.categories || []).join(' ') + ' ' + (b.mots_cles || ''));
  const dico = new Set(corpus.split(' '));
  let direct = 0;
  for (const mot of mots) {
    const formes = synonyms[mot] || [mot];
    if (formes.some(f => { const g = propre(f); return g.includes(' ') ? corpus.includes(g) : dico.has(g); })) direct++;
  }
  if (direct === mots.length) return 10 + mots.length;
  const cats = univers(mots);
  let poids = 0, touches = 0;
  for (const c of (b.categories || [])) if (cats.has(c)) { touches++; poids += cats.get(c); }
  if (touches) return (b.type === 'spécialisée' ? 6 : 3) + poids * 2 + touches + direct;
  if (cats.size && (b.categories || []).includes('Généraliste')) return 2 + direct;
  return direct;
}

function lienRecherche(b, terme) {
  if (!b.recherche_url) return null;
  try {
    const u = new URL(b.recherche_url + encodeURIComponent(terme));
    const hote = h => h.replace(/^www\./, '');
    if (u.protocol !== 'https:' || hote(u.hostname) !== hote(new URL(b.url).hostname)) return null;
    return u.href;
  } catch { return null; }
}
function lienWeb(b, terme) {
  try {
    const hote = new URL(b.url).hostname.replace(/^www\./, '');
    return 'https://www.google.com/search?q=' + encodeURIComponent(terme + ' site:' + hote);
  } catch { return null; }
}

function fiche(b, terme, territoireId) {
  const st = statutVers(b, territoireId);
  const art = elt('article');
  const titre = elt('h2');
  const lien = elt('a', b.nom); lien.href = b.url; lien.target = '_blank'; lien.rel = 'noopener noreferrer';
  titre.append(lien);
  const nomZone = (TERRITOIRES.find(t => t.id === territoireId) || {}).nom || '';
  if (st === 'confirme') titre.append(elt('span', 'Livraison confirmée · ' + nomZone, 'badge'));
  else if (st === 'declare') titre.append(elt('span', 'Déclarée par la boutique · ' + nomZone, 'badge doute'));
  else if (st === 'exclu') titre.append(elt('span', 'Ne livre pas ' + nomZone, 'badge non'));
  else titre.append(elt('span', 'À vérifier · ' + nomZone, 'badge doute'));
  titre.append(elt('span', b.type === 'spécialisée' ? 'spécialisée' : 'grande enseigne', 'badge type'));
  if (b.hors_tva) titre.append(elt('span', 'facturé hors TVA', 'badge eco'));
  if (b.sur_place) titre.append(elt('span', 'sur place', 'badge type'));
  if (b.partenaire_verifie) titre.append(elt('span', 'partenaire vérifié', 'badge'));
  art.append(titre);

  const faits = elt('div', '', 'faits');
  const ajoute = (k, v) => { if (v && v !== '—') { const d = elt('div'); d.append(elt('b', k + ' : '), document.createTextNode(v)); faits.append(d); } };
  ajoute('Frais de port', b.frais);
  ajoute('Gratuit dès', b.gratuit_des);
  ajoute('Délai', b.delai);
  ajoute('Transporteur', b.transporteur);
  ajoute('Octroi de mer / TVA', b.taxes);
  ajoute('Pays d’expédition', b.pays);
  art.append(faits);

  if (b.avertissement) art.append(elt('p', '⚠ ' + b.avertissement, 'alerte'));

  const zones = elt('div', '', 'zones');
  const conf = b.livraisons.filter(l => l.statut === 'confirme')
    .map(l => (TERRITOIRES.find(t => t.id === l.territoire_id) || {}).nom).filter(Boolean);
  zones.append(elt('span', conf.length ? 'Confirmé : ' + conf.join(', ') : 'Aucun territoire confirmé par une source'));
  art.append(zones);

  const actions = elt('div', '', 'actions');
  const mot = terme.trim() || 'produit';
  const interne = lienRecherche(b, mot);
  if (interne) {
    const a = elt('a', 'Chercher « ' + mot + ' » sur cette boutique', 'primaire');
    a.href = interne; a.target = '_blank'; a.rel = 'noopener noreferrer'; actions.append(a);
  } else {
    const w = lienWeb(b, mot);
    if (w) {
      const a = elt('a', 'Chercher « ' + mot + ' » sur ce site', 'primaire');
      a.href = w; a.target = '_blank'; a.rel = 'noopener noreferrer'; actions.append(a);
      actions.append(elt('span', 'via Google', 'note'));
    }
  }
  if (b.source) {
    const s = elt('a', 'Voir sa page de livraison'); s.href = b.source;
    s.target = '_blank'; s.rel = 'noopener noreferrer'; actions.append(s);
  }
  if (b.verifie_le) actions.append(elt('span', 'vérifié le ' + b.verifie_le.split('-').reverse().join('/'), 'note'));
  art.append(actions);
  return art;
}

/* ---------------------------------------------------------------
   Le globe et les territoires en orbite.
   Chaque territoire est un bouton posé autour de la Terre, relié
   au globe par une route aérienne animée. Reprise du prototype.
   --------------------------------------------------------------- */
const orbite = document.getElementById('orbit');

/* Chaque territoire a un cap, en degrés depuis le haut du globe.
   Négatif à gauche (Atlantique, Caraïbes), positif à droite
   (océan Indien, Pacifique) — comme sur une carte. Les positions
   sont recalculées à chaque redimensionnement, donc le dessin
   tient quelle que soit la taille du globe. */
const CAPS = {
  7: 0,      // Saint-Pierre-et-Miquelon, plein nord
  5: -42,    // Saint-Martin
  1: -72,    // Guadeloupe
  0: -100,   // Martinique
  2: -128,   // Guyane
  6: -156,   // Saint-Barthélemy
  10: 42,    // Wallis-et-Futuna
  3: 72,     // La Réunion
  4: 100,    // Mayotte
  9: 128,    // Nouvelle-Calédonie
  8: 156     // Polynésie française
};
let routes = null;

function monterOrbite() {
  if (!orbite) return;
  routes = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  routes.id = 'routes';
  routes.setAttribute('aria-hidden', 'true');
  orbite.append(routes);

  TERRITOIRES.forEach(t => {
    const b = elt('button', t.nom);
    b.type = 'button';
    b.onclick = () => { zone.value = String(t.id); afficher(); };
    orbite.append(b);
  });

  new ResizeObserver(tracerRoutes).observe(orbite);
  window.addEventListener('resize', tracerRoutes);
  tracerRoutes();
}

function tracerRoutes() {
  if (!routes || !orbite) return;
  const cadre = orbite.getBoundingClientRect();
  const image = orbite.querySelector('img');
  if (!cadre.width || !image) return;
  const cx0 = cadre.width / 2, cy0 = cadre.height / 2;
  const rayonGlobe = image.getBoundingClientRect().width / 2;
  const rayon = rayonGlobe * 0.68;
  const choisi = Number(zone.value);

  // Rayons de l'ellipse où se posent les étiquettes : large
  // horizontalement (les noms sont longs), serré verticalement.
  // L'ellipse suit le globe : les étiquettes restent à sa portée au
  // lieu de s'écarter vers les bords de la colonne. Bornée par le
  // cadre pour qu'aucune étiquette ne sorte.
  const large = Math.min(cadre.width / 2 - 62, rayonGlobe * 2.25);
  const haut = Math.min(cadre.height / 2 - 14, rayonGlobe * 1.6);

  routes.replaceChildren();

  orbite.querySelectorAll('button').forEach((bouton, i) => {
    const terr = TERRITOIRES[i];
    const cap = (terr && CAPS[terr.id] !== undefined) ? CAPS[terr.id] : (i * 360 / 11);
    const a = (cap - 90) * Math.PI / 180;        // 0° = haut
    bouton.style.left = (50 + Math.cos(a) * large / (cadre.width / 2) * 50) + '%';
    bouton.style.top = (50 + Math.sin(a) * haut / (cadre.height / 2) * 50) + '%';
    const actif = terr && terr.id === choisi;
    bouton.setAttribute('aria-pressed', String(actif));

    const r = bouton.getBoundingClientRect();
    const dx = r.left + r.width / 2 - cadre.left - cx0;
    const dy = r.top + r.height / 2 - cadre.top - cy0;
    const d = Math.hypot(dx, dy);
    if (!d) return;
    const u = dx / d, v = dy / d;
    const fin = d - Math.min(r.width / 2 / Math.abs(u || 1e-6), r.height / 2 / Math.abs(v || 1e-6)) - 6;
    const debut = Math.min(rayon, fin - 38);
    if (!(fin > debut)) return;
    const milieu = (debut + fin) / 2, courbe = Math.min(32, (fin - debut) * 0.24);
    const x = cx0 + fin * u, y = cy0 + fin * v;
    const qx = cx0 + milieu * u - v * courbe, qy = cy0 + milieu * v + u * courbe;
    const chemin = `M ${cx0 + debut * u} ${cy0 + debut * v} Q ${qx} ${qy} ${x} ${y}`;
    const couleur = actif ? '#ffce71' : '#9ffaf2';

    const forme = (type, attrs) => {
      const e = document.createElementNS(routes.namespaceURI, type);
      for (const [k, val] of Object.entries(attrs)) e.setAttribute(k, val);
      routes.append(e);
    };
    forme('path', { d: chemin, fill: 'none', stroke: '#081329', 'stroke-width': 4, opacity: .55 });
    forme('path', { d: chemin, fill: 'none', stroke: couleur, 'stroke-width': actif ? 3 : 2,
                    'stroke-dasharray': '9 6', class: 'flow' });
    forme('circle', { cx: cx0 + debut * u, cy: cy0 + debut * v, r: 3, fill: couleur });
    forme('path', { d: 'M0 0 L-12 -5 L-10 0 L-12 5 Z', fill: couleur,
                    transform: `translate(${x} ${y}) rotate(${Math.atan2(y - qy, x - qx) * 180 / Math.PI})` });
  });
}

/* Page d'accueil : tant que rien n'est demandé, on n'affiche pas la
   liste entière. On dit ce que contient la base et on invite à chercher. */
function accueil(territoireId) {
  const nomZone = (TERRITOIRES.find(t => t.id === territoireId) || {}).nom || '';
  const versIci = BOUTIQUES.filter(b => statutVers(b, territoireId) === 'confirme').length;

  resume.textContent = '';
  resultats.replaceChildren();

  const bloc = elt('div', '', 'accueil');
  bloc.append(elt('h2', 'Qu’est-ce que vous cherchez ?'));
  bloc.append(elt('p', 'Tapez un article — une pièce, un accessoire, une référence — et '
    + 'vous aurez les boutiques qui le vendent et qui expédient vers ' + nomZone + '.'));

  const chiffres = elt('div', '', 'chiffres');
  const bloc3 = (n, l) => { const d = elt('div'); d.append(elt('b', String(n)), elt('span', l)); return d; };
  chiffres.append(bloc3(versIci, 'boutiques confirmées vers ' + nomZone));
  chiffres.append(bloc3(BOUTIQUES.length, 'boutiques dans l’annuaire'));
  chiffres.append(bloc3(TERRITOIRES.length, 'territoires couverts'));
  bloc.append(chiffres);

  bloc.append(elt('p', 'Chaque condition de livraison affichée a été lue sur le site de la '
    + 'boutique : le lien de la page et la date figurent sur sa fiche.', 'note'));
  resultats.append(bloc);
}

function afficher() {
  const terme = q.value.trim();
  const territoireId = Number(zone.value);
  const cat = categorie.value;

  // Rien de demandé : on reste sur l'accueil.
  if (!terme && !cat && !specialisees.checked) {
    accueil(territoireId);
    tracerRoutes();
    return;
  }

  let liste = BOUTIQUES.filter(b => !(cat && !(b.categories || []).includes(cat)))
    .filter(b => !(specialisees.checked && b.type !== 'spécialisée'))
    .map(b => ({ b, score: pertinence(b, terme) }))
    .filter(x => x.score > 0);

  const rang = x => {
    const st = statutVers(x.b, territoireId);
    return (st === 'confirme' ? 1000 : st === 'declare' ? 500 : st === 'exclu' ? -1000 : 0) + x.score;
  };
  liste.sort((a, b) => rang(b) - rang(a) || a.b.nom.localeCompare(b.b.nom));

  const nomZone = (TERRITOIRES.find(t => t.id === territoireId) || {}).nom || '';
  const confirmees = liste.filter(x => statutVers(x.b, territoireId) === 'confirme').length;
  resume.textContent = liste.length
    ? `${liste.length} boutique${liste.length > 1 ? 's' : ''} pour « ${terme || 'tous les univers'} » vers ${nomZone} · ${confirmees} confirmée${confirmees > 1 ? 's' : ''} par source`
    : '';

  resultats.replaceChildren();
  if (!liste.length) {
    const vide = elt('article');
    vide.append(elt('h2', 'Aucune boutique pour cette recherche'));
    vide.append(elt('p', 'Essayez d’ajouter le type de produit : « radiateur tucson » plutôt que « tucson » seul.', 'note'));
    if (terme) {
      const act = elt('div', '', 'actions');
      const a = elt('a', 'Chercher « ' + terme + ' » sur le web', 'primaire');
      a.href = 'https://www.google.com/search?q=' + encodeURIComponent(terme + ' livraison outre-mer');
      a.target = '_blank'; a.rel = 'noopener noreferrer'; act.append(a); vide.append(act);
    }
    resultats.append(vide);
    return;
  }
  for (const x of liste) resultats.append(fiche(x.b, terme, territoireId));
  tracerRoutes();
}

async function demarrer() {
  try {
    const [terr, bout, livr] = await Promise.all([
      lire('/territoires?select=id,nom&order=id'),
      lire('/boutiques?select=*&order=nom'),
      lire('/livraisons?select=boutique_id,territoire_id,statut')
    ]);
    TERRITOIRES = terr;
    const parBoutique = new Map();
    for (const l of livr) {
      if (!parBoutique.has(l.boutique_id)) parBoutique.set(l.boutique_id, []);
      parBoutique.get(l.boutique_id).push(l);
    }
    BOUTIQUES = bout.map(b => ({ ...b, livraisons: parBoutique.get(b.id) || [] }));

    for (const t of TERRITOIRES) zone.add(new Option(t.nom, t.id));
    monterOrbite();
    const cats = [...new Set(BOUTIQUES.flatMap(b => b.categories || []))].sort((a, b) => a.localeCompare(b));
    for (const c of cats) categorie.add(new Option(c + ' (' + BOUTIQUES.filter(b => (b.categories || []).includes(c)).length + ')', c));

    const ex = document.getElementById('exemples');
    // Exemples cliquables, choisis dans l'univers réellement couvert.
    // À revoir quand le catalogue s'ouvrira à d'autres univers.
    for (const e of ['plaquette de frein', 'échappement inox', 'pare-chocs', 'amortisseur', 'jantes alu']) {
      const btn = elt('button', e); btn.type = 'button';
      btn.onclick = () => { q.value = e; afficher(); };
      ex.append(btn);
    }
    afficher();
  } catch (e) {
    resume.textContent = '';
    resultats.replaceChildren();
    const err = elt('div', 'L’annuaire n’a pas pu être chargé : ' + e.message + '. Réessayez dans un instant.', 'erreur');
    resultats.append(err);
  }
}

document.getElementById('formulaire').onsubmit = e => { e.preventDefault(); afficher(); };
document.getElementById('chercher').onclick = afficher;
categorie.onchange = afficher;
zone.onchange = afficher;
specialisees.onchange = afficher;
demarrer();
