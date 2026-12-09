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

/* « vers la Martinique », « vers Mayotte » : tous les territoires
   ne prennent pas d'article. */
const SANS_ARTICLE = new Set(['Mayotte', 'Saint-Martin', 'Saint-Barthélemy',
  'Saint-Pierre-et-Miquelon', 'Wallis-et-Futuna']);
function avecArticle(nom) {
  if (!nom || SANS_ARTICLE.has(nom)) return nom || '';
  if (/^la /i.test(nom)) return nom.charAt(0).toLowerCase() + nom.slice(1);
  return 'la ' + nom;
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

/* ---------------------------------------------------------------
   Les pictogrammes sont dans icones.js. Ils prennent la couleur du
   texte autour d'eux, donc ils suivent le thème sans retouche.
   --------------------------------------------------------------- */
function icone(nom, classe) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '1.8');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  if (classe) svg.setAttribute('class', classe);
  svg.innerHTML = (typeof ICONES !== 'undefined' && ICONES[nom]) || '';
  return svg;
}

/* Vignette d'une boutique : ses initiales sur un carré de couleur.
   La teinte vient du nom, donc elle ne bouge jamais pour une même
   boutique, et aucune requête n'est faite vers son site. */
function vignette(nom) {
  let somme = 0;
  for (let i = 0; i < nom.length; i++) somme = (somme * 31 + nom.charCodeAt(i)) % 360;
  const mots = nom.replace(/[^\p{L}\p{N} ]/gu, ' ').trim().split(/\s+/);
  const lettres = (mots.length > 1 ? mots[0][0] + mots[1][0] : nom.slice(0, 2)).toUpperCase();
  const d = elt('div', lettres, 'vignette');
  d.style.background = `linear-gradient(145deg, hsl(${somme} 52% 42%), hsl(${(somme + 28) % 360} 56% 30%))`;
  return d;
}

function fiche(b, terme, territoireId) {
  const st = statutVers(b, territoireId);
  const nomZone = (TERRITOIRES.find(t => t.id === territoireId) || {}).nom || '';
  const art = elt('article');

  // ---- colonne 1 : la vignette
  art.append(vignette(b.nom));

  // ---- colonne 2 : qui, quel statut, pourquoi
  const corps = elt('div', '', 'corps');
  const titre = elt('h2');
  const lien = elt('a', b.nom);
  lien.href = b.url; lien.target = '_blank'; lien.rel = 'noopener noreferrer';
  suivreClic(lien, b, 'fiche');
  titre.append(lien);
  corps.append(titre);

  const pastilles = elt('div', '', 'pastilles');
  const pastille = (texte, classe, ic) => {
    const s = elt('span', '', 'badge' + (classe ? ' ' + classe : ''));
    if (ic) s.append(icone(ic));
    s.append(document.createTextNode(texte));
    pastilles.append(s);
  };
  if (st === 'confirme') pastille('Livraison confirmée', '', 'livraison-confirmee');
  else if (st === 'declare') pastille('Déclarée par la boutique', 'doute', 'livraison-declaree');
  else if (st === 'exclu') pastille('Ne livre pas ' + avecArticle(nomZone), 'non', 'ne-livre-pas');
  else pastille('À vérifier', 'doute', 'livraison-declaree');
  pastille(b.type === 'spécialisée' ? 'spécialisée' : 'grande enseigne', 'type');
  if (b.hors_tva) pastille('facturé hors TVA', 'eco', 'hors-taxe');
  if (b.sur_place) pastille('sur place', 'type', 'boutique-locale');
  if (b.partenaire_verifie) pastille('partenaire vérifié', '');
  corps.append(pastilles);

  // La phrase qui explique, puis le lien vers la preuve
  // Certaines fiches portent des « Non précisé », « Non annoncé », « — » :
  // les afficher reviendrait à remplir l'écran de vide.
  const VIDES = /^(—|-|non (precise|précisé|annonce|annoncé|communique|communiqué|indique|indiqué)|inconnu|n\/a|nc)$/i;
  const dit = v => v && !VIDES.test(String(v).trim());
  const quoi = [];
  if (dit(b.delai)) quoi.push('Délai : ' + b.delai);
  if (dit(b.frais)) quoi.push('Frais de port : ' + b.frais);
  if (dit(b.gratuit_des)) quoi.push('Gratuit dès ' + b.gratuit_des);
  if (dit(b.transporteur)) quoi.push('Transporteur : ' + b.transporteur);
  if (dit(b.taxes)) quoi.push(b.taxes);
  if (quoi.length) corps.append(elt('p', quoi.join(' · '), 'conditions'));

  if (b.source) {
    const s = elt('a', '', 'source');
    s.href = b.source; s.target = '_blank'; s.rel = 'noopener noreferrer';
    suivreClic(s, b, 'source');
    s.append(document.createTextNode('Voir la source'), icone('source-verifiee'));
    const ligne = elt('p', '', 'ligne-source');
    ligne.append(s);
    if (b.verifie_le) {
      ligne.append(elt('span', ' lue le ' + b.verifie_le.split('-').reverse().join('/'), 'note'));
    }
    corps.append(ligne);
  }

  if (b.avertissement) {
    const a = elt('p', '', 'alerte');
    a.append(icone('livraison-declaree'), document.createTextNode(b.avertissement));
    corps.append(a);
  }
  art.append(corps);

  // ---- colonne 3 : l'action
  const mot = terme.trim() || 'produit';
  const interne = lienRecherche(b, mot);
  const bloc = elt('div', '', 'bloc-action');
  const a = elt('a', '', 'primaire');
  a.target = '_blank'; a.rel = 'noopener noreferrer';
  if (interne) {
    a.href = interne;
    a.append(document.createTextNode('Chercher sur cette boutique'), icone('fleche'));
  } else {
    a.href = lienWeb(b, mot) || b.url;
    a.append(document.createTextNode('Chercher sur ce site'), icone('fleche'));
  }
  suivreClic(a, b, 'recherche');
  bloc.append(a);
  if (!interne) bloc.append(elt('span', 'via Google', 'note'));
  art.append(bloc);

  return art;
}

function accueil(territoireId) {
  const nomZone = (TERRITOIRES.find(t => t.id === territoireId) || {}).nom || '';
  const versIci = BOUTIQUES.filter(b => statutVers(b, territoireId) === 'confirme').length;

  resume.textContent = '';
  resultats.replaceChildren();

  const bloc = elt('div', '', 'accueil');
  bloc.append(elt('h2', 'Qu’est-ce que vous cherchez ?'));
  bloc.append(elt('p', 'Tapez un article — une pièce, un accessoire, une référence — et '
    + 'vous aurez les boutiques qui le vendent et qui expédient vers ' + avecArticle(nomZone) + '.'));

  const chiffres = elt('div', '', 'chiffres');
  const bloc3 = (n, l) => { const d = elt('div'); d.append(elt('b', String(n)), elt('span', l)); return d; };
  chiffres.append(bloc3(versIci, 'boutiques confirmées vers ' + avecArticle(nomZone)));
  chiffres.append(bloc3(BOUTIQUES.length, 'boutiques dans l’annuaire'));
  chiffres.append(bloc3(TERRITOIRES.length, 'territoires couverts'));
  bloc.append(chiffres);

  bloc.append(elt('p', 'Chaque condition de livraison affichée a été lue sur le site de la '
    + 'boutique : le lien de la page et la date figurent sur sa fiche.', 'note'));
  resultats.append(bloc);
}

// Journal d'usage anonyme : un compteur, rien d'autre. Ni cookie,
// ni adresse, ni identifiant — juste « une visite a eu lieu » et
// « quelqu'un a cherché tel mot vers tel territoire », pour savoir
// si le site sert à quelqu'un.
function journal(type, terme) {
  try {
    // Les visites de l'éditeur ne comptent pas : ce navigateur est marqué
    // dès qu'il ouvre la page admin (ou /?moi). /?moi=0 retire la marque.
    const q = new URLSearchParams(location.search).get('moi');
    if (q === '0') localStorage.removeItem('yoka_moi');
    else if (q !== null) localStorage.setItem('yoka_moi', '1');
    if (localStorage.getItem('yoka_moi')) return;
    fetch(API + '/journal', {
      method: 'POST',
      headers: { apikey: CLE, Authorization: 'Bearer ' + CLE,
                 'Content-Type': 'application/json', Prefer: 'return=minimal' },
      keepalive: true,
      body: JSON.stringify({
        type, terme: terme || null,
        territoire: zone.selectedOptions[0] ? zone.selectedOptions[0].textContent : null,
      }),
    }).catch(() => {});
  } catch (e) { /* le journal ne doit jamais gêner la recherche */ }
}

// Compte les clics qui partent vers une boutique (nom + nature du lien), pour
// pouvoir dire à chaque boutique combien de visiteurs on lui a envoyés.
// Même règle que le reste du journal : anonyme, et les visites de l'éditeur
// ne comptent pas. Le clic du milieu (nouvel onglet) est compté aussi.
function suivreClic(lien, b, nature) {
  const f = () => journal('clic', b.nom + ' · ' + nature);
  lien.addEventListener('click', f);
  lien.addEventListener('auxclick', f);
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

  journal('recherche', terme || cat || 'spécialisées');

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
  resume.replaceChildren();
  if (liste.length) {
    const h = elt('h2', '', 'titre-liste');
    h.append(icone('boutique-specialisee'), document.createTextNode('Boutiques qui livrent vers ' + avecArticle(nomZone)));
    resume.append(h);
    const n = liste.length, c = confirmees;
    resume.append(elt('p', `${n} boutique${n > 1 ? 's' : ''} pour « ${terme || 'tous les univers'} »`
      + ` · ${c} confirmée${c > 1 ? 's' : ''} par une source`, 'compte'));
  }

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
    journal('visite');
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

// Le logotype ramène à l'accueil : on vide la recherche et les filtres,
// on garde la destination choisie, et on remonte en haut de page.
document.getElementById('accueil-lien').onclick = e => {
  e.preventDefault();
  q.value = '';
  categorie.value = '';
  specialisees.checked = false;
  afficher();
  window.scrollTo({ top: 0, behavior: 'smooth' });
};

document.getElementById('formulaire').onsubmit = e => { e.preventDefault(); afficher(); };
document.getElementById('chercher').onclick = afficher;
categorie.onchange = afficher;
zone.onchange = afficher;
specialisees.onchange = afficher;
demarrer();
