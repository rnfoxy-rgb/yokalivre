// Yokalivré — interrogation de la base et moteur de recherche
const API = 'https://mhjwzcftxcbkgoclxvtp.supabase.co/rest/v1';
const CLE = 'sb_publishable_DafJ7MQeazZQct5PrYRnSA_dS9inKZz';

const q = document.getElementById('q');
const zone = document.getElementById('zone');
const origine = document.getElementById('origine');
// Destination choisie : null tant que le visiteur n'en a pas (jamais de valeur par défaut).
const dest = () => zone.value === '' ? null : Number(zone.value);
const versTxt = nom => nom ? 'vers ' + avecArticle(nom) : 'vers votre destination';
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

const EN = new Set(['Martinique', 'Guadeloupe', 'Guyane', 'Polynésie française', 'Nouvelle-Calédonie']);
const lieuTxt = nom => nom ? (EN.has(nom) ? 'en ' : 'à ') + nom : 'vers votre destination';

function statutVers(b, territoireId) {
  const l = b.livraisons.find(x => x.territoire_id === territoireId);
  return l ? l.statut : 'inconnu';
}

/* Tolérance aux fautes de frappe : un mot inconnu (« trotinette ») est
   rapproché du mot connu le plus proche (« trottinette »), à une ou deux
   lettres près. Le vocabulaire = lexique des univers + mots des boutiques. */
let VOCAB = null;
const CORRIGES = new Map();
function distance(a, b, max) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prec = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cour = [i];
    let min = i;
    for (let j = 1; j <= b.length; j++) {
      cour[j] = Math.min(prec[j] + 1, cour[j - 1] + 1, prec[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (cour[j] < min) min = cour[j];
    }
    if (min > max) return max + 1;
    prec = cour;
  }
  return prec[b.length];
}
function corrige(mot) {
  if (mot.length < 5) return mot;
  if (!VOCAB) {
    VOCAB = new Set();
    for (const [, set] of LEX) for (const m of set) VOCAB.add(m);
    for (const b of BOUTIQUES) {
      for (const m of propre(b.nom + ' ' + (b.categories || []).join(' ') + ' ' + (b.mots_cles || '')).split(' ')) if (m.length > 2) VOCAB.add(m);
    }
  }
  if (VOCAB.has(mot) || VOCAB.has(mot.replace(/s$/, '')) || VOCAB.has(mot.replace(/x$/, ''))) return mot;
  if (CORRIGES.has(mot)) return CORRIGES.get(mot);
  const max = mot.length >= 9 ? 2 : 1;
  let meilleur = mot, d0 = max + 1;
  for (const m of VOCAB) {
    if (m.length < 4 || m[0] !== mot[0]) continue;
    const d = distance(mot, m, max);
    if (d < d0) { d0 = d; meilleur = m; }
  }
  CORRIGES.set(mot, meilleur);
  return meilleur;
}

/* Mots tapés, nettoyés et corrigés. Un mot d'accessoire (« batterie », « chargeur », « coque »…)
   suivi d'un appareil connu (« batterie perceuse ») ne choisit pas l'univers : c'est l'appareil
   qui le fait. Sinon « batterie perceuse » remonterait tous les sites auto et moto. */
const ACCESSOIRES = new Set(['batterie', 'batteries', 'chargeur', 'chargeurs', 'pile', 'piles', 'accu', 'accus',
  'housse', 'housses', 'coque', 'coques', 'etui', 'etuis', 'cable', 'cables', 'adaptateur', 'adaptateurs']);
function termes(terme) {
  const mots = expressions(propre(terme)).split(' ').filter(x => (x.length > 2 || COURTS.has(x)) && !STOP.has(x)).map(corrige);
  const appareils = mots.filter(m => !ACCESSOIRES.has(m));
  if (appareils.length && appareils.length < mots.length && univers(appareils).size) {
    return { mots, cles: appareils, cats: univers(appareils), accessoire: true };
  }
  return { mots, cles: mots, cats: univers(mots), accessoire: false };
}

function pertinence(b, terme) {
  const { mots, cats } = termes(terme);
  if (!mots.length) return 1;
  const corpus = propre(b.nom + ' ' + (b.categories || []).join(' ') + ' ' + (b.mots_cles || ''));
  const dico = new Set(corpus.split(' '));
  let direct = 0;
  for (const mot of mots) {
    const formes = synonyms[mot] || [mot];
    if (formes.some(f => { const g = propre(f); return g.includes(' ') ? corpus.includes(g) : dico.has(g); })) direct++;
  }
  for (const [u, permis] of Object.entries(EXCLUSIF)) if (cats.has(u)) {
    if (!(b.categories || []).some(c => permis.includes(c))) return 0;
    for (const k of [...cats.keys()]) if (!permis.includes(k)) cats.delete(k);
    for (const p of permis) if (!cats.has(p)) cats.set(p, 1);
  }
  // Tous les mots trouvés chez la boutique : on départage par l'univers,
  // sinon « casque moto » met à égalité un motard et un vendeur de casques
  // audio Motorola.
  if (direct === mots.length) {
    let bonus = 0;
    for (const c of (b.categories || [])) if (cats.has(c)) bonus += cats.get(c);
    return 10 + mots.length + bonus;
  }
  let poids = 0, touches = 0;
  for (const c of (b.categories || [])) if (cats.has(c)) { touches++; poids += cats.get(c); }
  if (touches) return (b.type === 'spécialisée' ? 6 : 3) + poids * 2 + touches + direct;
  if (cats.size && (b.categories || []).includes('Généraliste')) return 2 + direct;
  return direct;
}

// Catalogue connu (au moins 5 mots relevés) et AUCUN des mots tapés dedans : on ne le cache pas
// (le vocabulaire relevé est court), mais on le range en bas, sous un séparateur.
// Hors sujet : le mot cherché appartient à un univers (ex. « short » → Mode),
// la boutique n'a pas cet univers et son catalogue ne cite pas le mot.
// Elle n'est pas affichée du tout (Fnac pour « short »).
function horsSujet(b, terme) {
  const { mots, cles, cats } = termes(terme);
  if (!mots.length) return false;
  // Les vraies places de marché (Amazon, eBay) vendent de tout
  if (/\bmarketplace\b/.test(propre(b.mots_cles || ''))) return false;
  if (!cats.size || (b.categories || []).some(c => cats.has(c))) return false;
  const corpus = propre(b.nom + ' ' + (b.mots_cles || ''));
  const dico = new Set(corpus.split(' '));
  const cite = mot => (synonyms[mot] || [mot]).some(f => {
    const g = propre(f); return g.includes(' ') ? corpus.includes(g) : dico.has(g);
  });
  return !cles.some(cite);
}

function catalogueDoute(b, terme) {
  const { mots, cles, cats } = termes(terme);
  if (!mots.length) return false;
  if (propre(b.mots_cles || '').split(' ').filter(Boolean).length < 5) return false;
  const corpus = propre(b.nom + ' ' + (b.categories || []).join(' ') + ' ' + (b.mots_cles || ''));
  const dico = new Set(corpus.split(' '));
  const trouve = mot => (synonyms[mot] || [mot]).some(f => {
    const g = propre(f); return g.includes(' ') ? corpus.includes(g) : dico.has(g);
  });
  if (!cles.some(trouve)) return true;
  // Un seul mot en commun et un univers sans rapport : « batterie start stop »
  // ne doit pas mettre une boutique de drones (batteries LiPo) devant les sites auto.
  if (cats.size && !cles.every(trouve) && !(b.categories || []).some(c => cats.has(c))) return true;
  return false;
}

// Niveau de correspondance entre la boutique et ce qui est tapé :
// 2 = le catalogue cite tous les mots clés, 1 = il en cite au moins un,
// 0 = même univers seulement (suggestion large, jamais une preuve que le produit est vendu).
function niveauMatch(b, terme) {
  const { mots, cles } = termes(terme);
  if (!mots.length) return 2;
  const texte = propre(b.nom + ' ' + (b.categories || []).join(' ') + ' ' + (b.mots_cles || ''));
  const dico = new Set(texte.split(' '));
  const cite = mot => (synonyms[mot] || [mot]).some(f => {
    const g = propre(f); return g.includes(' ') ? texte.includes(g) : dico.has(g);
  });
  const n = cles.filter(cite).length;
  return n === cles.length ? 2 : n > 0 ? 1 : 0;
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

const NOM_COURT = { 'Saint-Pierre-et-Miquelon': 'Saint-Pierre', 'Polynésie française': 'Polynésie',
  'Nouvelle-Calédonie': 'N.-Calédonie', 'Wallis-et-Futuna': 'Wallis', 'Saint-Barthélemy': 'Saint-Barth' };

function monterOrbite() {
  const liste = document.getElementById('territoires');
  if (!liste) return;
  TERRITOIRES.forEach(t => {
    const b = elt('button', '');
    const dr = drapeau(t.nom); if (dr) b.append(dr);
    b.append(document.createTextNode(NOM_COURT[t.nom] || t.nom)); b.title = t.nom;
    b.type = 'button';
    b.onclick = () => { zone.value = String(t.id); memoriserDest(); majDrapeauSel(zone); afficher(); };
    liste.append(b);
  });
  tracerRoutes();
}

// Met en évidence la pastille du territoire choisi.
function tracerRoutes() {
  const choisi = dest();
  document.querySelectorAll('#territoires button').forEach((bouton, i) => {
    const terr = TERRITOIRES[i];
    bouton.setAttribute('aria-pressed', String(!!terr && terr.id === choisi));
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

/* ---------- Avis des clients ----------
   Un avis n'apparaît qu'après relecture (colonne « valide »). Il compte dans
   l'ordre à partir de 3 avis validés, avec un bonus plafonné à ±30 points :
   la preuve par la source reste toujours le critère principal. */
const AVIS = new Map();
function statsAvis(b) {
  const l = AVIS.get(b.id) || [];
  const notes = l.map(a => a.note).filter(n => n);
  return { l, n: l.length, recus: l.filter(a => a.recu === 'oui').length,
           moy: notes.length ? notes.reduce((x, y) => x + y, 0) / notes.length : null };
}
function bonusAvis(b) {
  const { n, moy } = statsAvis(b);
  return n >= 3 && moy !== null ? Math.max(-30, Math.min(30, (moy - 3) * 15)) : 0;
}
function resumeAvis(b) {
  const { l, n, recus, moy } = statsAvis(b);
  if (!n) return null;
  const d = document.createElement('details'); d.className = 'avis-resume';
  const sm = document.createElement('summary');
  sm.textContent = (moy !== null ? '★ ' + moy.toFixed(1).replace('.', ',') + ' · ' : '')
    + n + ' avis de client' + (n > 1 ? 's' : '') + (recus ? ' · ' + recus + ' confirm' + (recus > 1 ? 'ent' : 'e') + ' avoir reçu leur colis' : '');
  d.append(sm);
  for (const a of l.slice(0, 5)) {
    const p = elt('p', '', 'avis-ligne');
    const quand = a.cree_le ? new Date(a.cree_le).toLocaleDateString('fr-FR') : '';
    p.append(elt('b', (a.note ? '★'.repeat(a.note) : '') + ' ' + (a.recu === 'oui' ? 'Colis reçu' + (a.delai_jours ? ' en ' + a.delai_jours + ' j' : '') : a.recu === 'non' ? 'Colis non reçu' : 'Colis pas encore arrivé')));
    if (a.commentaire) p.append(elt('span', a.commentaire));
    p.append(elt('small', quand + ' · avis non vérifié par un justificatif d’achat, relu par Yokalivré'));
    d.append(p);
  }
  return d;
}
function boutonAvis(b) {
  const bt = elt('button', 'J’ai commandé ici : donner mon avis', 'avis-bouton');
  bt.type = 'button';
  bt.addEventListener('click', () => ouvrirAvis(b));
  return bt;
}
function ouvrirAvis(b) {
  let dlg = document.getElementById('dlg-avis');
  if (dlg) dlg.remove();
  dlg = document.createElement('dialog'); dlg.id = 'dlg-avis'; dlg.className = 'dlg-avis';
  const deja = (() => { try { return localStorage.getItem('yoka_avis_' + b.id); } catch (e) { return null; } })();
  const f = document.createElement('form'); f.method = 'dialog';
  f.innerHTML = `
    <h3>Votre commande chez ${'<span class="nom"></span>'}</h3>
    <p class="avis-aide">Votre avis aide les autres à savoir si la boutique livre vraiment. Il sera relu avant d’être affiché.</p>
    <fieldset><legend>Avez-vous reçu votre colis ?</legend>
      <label><input type="radio" name="recu" value="oui" required> Oui, reçu</label>
      <label><input type="radio" name="recu" value="pas_encore"> Pas encore arrivé</label>
      <label><input type="radio" name="recu" value="non"> Non, jamais arrivé</label>
    </fieldset>
    <label class="avis-champ">Délai de livraison, en jours (facultatif)
      <input type="number" name="delai" min="1" max="365" inputmode="numeric"></label>
    <fieldset><legend>Votre note</legend>
      <div class="avis-notes">${[1,2,3,4,5].map(n => `<label><input type="radio" name="note" value="${n}"><span>${n} ★</span></label>`).join('')}</div>
    </fieldset>
    <label class="avis-champ">Commentaire (facultatif, 500 caractères)
      <textarea name="com" maxlength="500" rows="3" placeholder="Ex. : arrivé en bon état, frais de port conformes à la fiche"></textarea></label>
    <input type="text" name="site" tabindex="-1" autocomplete="off" class="miel" aria-hidden="true">
    <p class="avis-note">Avis non vérifié par un justificatif d’achat. N’indiquez aucune donnée personnelle (nom, adresse, téléphone).</p>
    <div class="avis-actions"><button type="button" class="annuler">Annuler</button><button type="submit" class="envoyer">Envoyer mon avis</button></div>
    <p class="avis-etat" role="status"></p>`;
  f.querySelector('.nom').textContent = b.nom;
  const etat = f.querySelector('.avis-etat');
  if (deja) { etat.textContent = 'Vous avez déjà donné votre avis sur cette boutique depuis cet appareil. Merci !'; f.querySelector('.envoyer').disabled = true; }
  f.querySelector('.annuler').onclick = () => dlg.close();
  f.addEventListener('submit', async e => {
    e.preventDefault();
    const d = new FormData(f);
    if (d.get('site')) { dlg.close(); return; }               // champ piège : un robot l'a rempli
    const com = String(d.get('com') || '').trim().slice(0, 500);
    const corps = {
      boutique_id: b.id, territoire_id: dest(), recu: d.get('recu'),
      delai_jours: d.get('delai') ? Number(d.get('delai')) : null,
      note: d.get('note') ? Number(d.get('note')) : null,
      commentaire: com || null
    };
    const bt = f.querySelector('.envoyer'); bt.disabled = true; etat.textContent = 'Envoi…';
    try {
      const r = await fetch(API + '/avis', { method: 'POST',
        headers: { apikey: CLE, Authorization: 'Bearer ' + CLE, 'Content-Type': 'application/json', Prefer: 'return=minimal' },
        body: JSON.stringify(corps) });
      if (!r.ok) throw new Error(r.status);
      try { localStorage.setItem('yoka_avis_' + b.id, '1'); } catch (e2) {}
      f.innerHTML = '<h3>Merci !</h3><p>Votre avis sera affiché après relecture.</p><div class="avis-actions"><button type="button" class="envoyer">Fermer</button></div>';
      f.querySelector('.envoyer').onclick = () => dlg.close();
    } catch (err) {
      etat.textContent = 'Impossible d’envoyer votre avis pour le moment. Réessayez plus tard.'; bt.disabled = false;
    }
  });
  dlg.append(f); document.body.append(dlg);
  dlg.addEventListener('close', () => dlg.remove());
  dlg.showModal();
}

// Boutique installée dans un territoire d'outre-mer (le champ pays porte alors
// le nom du territoire) : l'« interdom », souvent plus rapide et sans métropole.
// Îles voisines hors outre-mer français, rangées avec lui (boutiques des escales de croisière).
const ILES_VOISINES = ['Sint Maarten', 'Sainte-Lucie', 'Dominique', 'Antigua-et-Barbuda', 'Barbade', 'Curaçao', 'Aruba', 'Trinité-et-Tobago'];
const estOutreMer = b => !!b.pays && (TERRITOIRES.some(t => t.nom === b.pays) || ILES_VOISINES.includes(b.pays));

function fiche(b, terme, territoireId, aVerifier) {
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
  // Elle vend ce type d'article mais le modèle ou le stock reste inconnu : on ne promet rien.
  if (aVerifier) {
    pastille('Produit à vérifier chez le marchand', 'doute long');
    if (aVerifier.accessoire) pastille('Compatibilité à confirmer avec votre modèle', 'doute long');
  }
  if (b.hors_tva) pastille('facturé hors TVA', 'eco', 'hors-taxe');
  if (b.sur_place || (estOutreMer(b) && b.pays === nomZone)) pastille('sur place', 'type', 'boutique-locale');
  else if (estOutreMer(b) && st !== 'exclu') pastille('expédie depuis ' + (ILES_VOISINES.includes(b.pays) ? b.pays : avecArticle(b.pays)), 'eco', 'boutique-locale');
  if (b.partenaire_verifie) pastille('partenaire vérifié', '');
  corps.append(pastilles);
  const ra = resumeAvis(b); if (ra) corps.append(ra);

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

  // Source cassée 2 contrôles de suite (robot quotidien) : le lien n'est plus affiché
  if (b.source && !((b.source_echecs || 0) >= 2)) {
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
  // Le bouton ouvre toujours la page d'accueil de la boutique (contrôlée chaque
  // jour par le robot) : plus de page Google ni de recherche interne qui casse.
  const sansMot = !terme.trim();
  const bloc = elt('div', '', 'bloc-action');
  const a = elt('a', '', 'primaire');
  a.target = '_blank'; a.rel = 'noopener noreferrer';
  a.href = b.url;
  a.append(document.createTextNode('Voir la boutique'), icone('fleche'));
  suivreClic(a, b, sansMot ? 'fiche' : 'recherche');
  bloc.append(a);
  bloc.append(boutonAvis(b));
  art.append(bloc);

  return art;
}


/* Encart publicitaire : réexpéditeurs. Toujours marqué « Publicité », toujours
   séparé de la liste (qui reste classée sur la livraison confirmée). */
const REEXPEDITEURS = [
  { nom: 'ColisExpat', image: 'pub-colisexpat.webp', url: 'https://www.colisexpat.com/', texte: 'Reçoit vos achats en Europe et vous les renvoie en outre-mer.' },
  { nom: 'Easy Delivery', image: 'pub-easydelivery.webp', url: 'https://www.easy-delivery.com/', texte: 'Réexpédition depuis la France vers la Martinique, la Guadeloupe, la Réunion…' },
  { nom: 'MyUS', image: 'pub-myus.webp', url: 'https://www.myus.com/', texte: 'Une adresse aux États-Unis pour acheter là-bas, puis envoi vers chez nous.' },
];
function encartPub() {
  const bloc = elt('aside', '', 'pub');
  bloc.setAttribute('aria-label', 'Publicité');
  const tete = elt('div', '', 'pub-tete');
  tete.append(elt('span', 'Publicité', 'pub-etiquette'),
    elt('strong', 'Malgré tout le soin apporté, il se peut qu’une boutique ne livre pas chez nous. Dans ce cas, voici une liste de (partenaires) pour faire expédier vos achats.'));
  bloc.append(tete);
  const liste = elt('div', '', 'pub-liste');
  for (const r of REEXPEDITEURS) {
    const a = elt('a', '', 'pub-carte');
    a.href = r.url; a.target = '_blank'; a.rel = 'sponsored noopener noreferrer';
    if (r.image) {
      const vis = elt('div', '', 'pub-visuel');
      const im = document.createElement('img');
      im.src = r.image; im.alt = ''; im.loading = 'lazy'; im.width = 600; im.height = 340; im.className = 'pub-image';
      im.onerror = () => { vis.remove(); a.append(elt('b', r.nom), elt('span', r.texte)); };   // sans image : carte texte seule
      vis.append(im, elt('div', '', 'pub-legende'));
      vis.lastChild.append(elt('b', r.nom), elt('span', r.texte));
      a.append(vis);
    } else {
      a.append(elt('b', r.nom), elt('span', r.texte));
    }
    a.addEventListener('click', () => journal('clic', r.nom + ' · publicité'));
    liste.append(a);
  }
  bloc.append(liste, elt('p', 'Ce sont des services payants, en plus du prix de la boutique : vérifiez leurs frais et leurs conditions. Leur présence ici ne change pas le classement des boutiques.', 'pub-note'));
  return bloc;
}

/* ---------- Proposer son site ----------
   Formulaire ouvert à tous (vendeur, visiteur, annonceur). Il écrit dans la table
   « propositions », jamais lisible publiquement. Proposer un site ne change pas le classement. */
function encartProposer() {
  const bloc = elt('div', '', 'proposer');
  const txt = elt('div');
  txt.append(elt('strong', 'Vous vendez en ligne, ou vous connaissez une boutique qui livre loin ?'),
    elt('span', 'Proposez un site : c’est gratuit et cela ne change pas le classement. Une boutique n’est « confirmée » que si une source le prouve.'));
  const bt = elt('button', 'Proposer un site', 'proposer-bouton'); bt.type = 'button';
  bt.addEventListener('click', ouvrirProposition);
  bloc.append(txt, bt);
  return bloc;
}
function ouvrirProposition() {
  let dlg = document.getElementById('dlg-avis');
  if (dlg) dlg.remove();
  dlg = document.createElement('dialog'); dlg.id = 'dlg-avis'; dlg.className = 'dlg-avis';
  const f = document.createElement('form'); f.method = 'dialog';
  f.innerHTML = `
    <h3>Proposer un site</h3>
    <p class="avis-aide">Un robot lit le site et sa page de livraison : s’il trouve la preuve qu’il livre, la boutique apparaît en général dans l’heure. Sinon, nous vérifions à la main.</p>
    <fieldset><legend>Vous êtes…</legend>
      <label><input type="radio" name="nature" value="vendeur" required> Le vendeur de ce site</label>
      <label><input type="radio" name="nature" value="visiteur"> Un client qui connaît cette boutique</label>
      <label><input type="radio" name="nature" value="annonceur"> Un service qui veut faire de la publicité</label>
    </fieldset>
    <label class="avis-champ">Nom du site ou du service
      <input type="text" name="nom" required maxlength="120"></label>
    <label class="avis-champ">Adresse du site (https://…)
      <input type="text" inputmode="url" name="url" required maxlength="300" value="https://" autocomplete="url" spellcheck="false"></label>
    <label class="avis-champ">Pays d’où il expédie (facultatif)
      <input type="text" name="pays" maxlength="80" list="liste-pays" placeholder="Choisissez ou écrivez un pays (ex. : Allemagne)"></label>
    <datalist id="liste-pays"></datalist>
    <fieldset><legend>Livré vers… (au moins une destination)</legend><div class="avis-terr"></div>
      <input type="text" name="autre" maxlength="120" placeholder="Autre destination (pays ou territoire), si elle n’est pas dans la liste"></fieldset>
    <label class="avis-champ">Ce que vend le site : mots-clés, séparés par des virgules
      <input type="text" name="mots" required maxlength="400" placeholder="ex. : voitures RC, Traxxas, pièces détachées, batteries LiPo"></label>
    <p class="avis-note">Les mots-clés servent à ranger le site dans le bon univers. Les mots comme « pas cher » ou « promo » ne sont pas pris en compte.</p>
    <label class="avis-champ">Page de ses conditions de livraison (facultatif, accélère la vérification)
      <input type="text" inputmode="url" name="source" maxlength="400" value="https://" spellcheck="false"></label>
    <label class="avis-champ">Votre e-mail, pour vous répondre
      <input type="email" name="contact" required maxlength="200" autocomplete="email"></label>
    <label class="avis-champ">Message (facultatif)
      <textarea name="message" maxlength="600" rows="3"></textarea></label>
    <input type="text" name="site" tabindex="-1" autocomplete="off" class="miel" aria-hidden="true">
    <p class="avis-note">Votre e-mail sert uniquement à vous répondre au sujet de cette proposition. Il n’est jamais affiché.</p>
    <div class="avis-actions"><button type="button" class="annuler">Annuler</button><button type="submit" class="envoyer">Envoyer</button></div>
    <p class="avis-etat" role="status"></p>`;
  // les pays déjà dans la liste de recherche sont proposés ; tout autre pays peut être écrit
  const dl = f.querySelector('#liste-pays');
  for (const o of origine.options) if (o.value) dl.append(new Option(o.value));
  const zt = f.querySelector('.avis-terr');
  for (const t of TERRITOIRES) {
    const l = document.createElement('label'); const i = document.createElement('input');
    i.type = 'checkbox'; i.name = 'terr'; i.value = t.nom; l.append(i, document.createTextNode(' ' + t.nom)); zt.append(l);
  }
  const etat = f.querySelector('.avis-etat');
  f.querySelector('.annuler').onclick = () => dlg.close();
  f.addEventListener('submit', async e => {
    e.preventDefault();
    const d = new FormData(f);
    if (d.get('site')) { dlg.close(); return; }
    const dests = d.getAll('terr').concat(String(d.get('autre') || '').trim() ? [String(d.get('autre')).trim()] : []);
    if (!dests.length) { etat.textContent = 'Choisissez au moins une destination.'; zt.scrollIntoView({ block: 'center' }); return; }
    // Les champs d'adresse sont pré-remplis avec « https:// » : on accepte qu'on colle
    // une adresse complète par-dessus, qu'on efface le préfixe, ou qu'on n'écrive rien.
    const adresse = v => {
      let a = String(v || '').trim().replace(/\s+/g, '');
      a = a.replace(/^(https?:\/\/)+(?=https?:\/\/)/i, '');
      if (/^https?:\/\/?$/i.test(a) || !a) return '';
      if (!/^https?:\/\//i.test(a)) a = 'https://' + a.replace(/^\/+/, '');
      return /^https?:\/\/[^\/\s]+\.[^\/\s]{2,}/i.test(a) ? a : null;
    };
    const url = adresse(d.get('url'));
    if (!url) { etat.textContent = 'Indiquez l’adresse du site, par exemple https://www.maboutique.fr'; f.querySelector('[name=url]').focus(); return; }
    const sourceNette = adresse(d.get('source'));
    if (sourceNette === null) { etat.textContent = 'L’adresse de la page de livraison ne semble pas valide.'; f.querySelector('[name=source]').focus(); return; }
    const mots = String(d.get('mots') || '').trim();
    if (!mots) { etat.textContent = 'Indiquez ce que vend le site, en quelques mots-clés.'; return; }
    const source = sourceNette;
    const bt = f.querySelector('.envoyer'); bt.disabled = true; etat.textContent = 'Envoi…';
    const corps = {
      // la base ne connaît que « boutique » et « publicite » : le rôle exact est noté dans le message
      nature: d.get('nature') === 'annonceur' ? 'publicite' : 'boutique',
      nom: String(d.get('nom')).trim(), url,
      pays: String(d.get('pays') || '').trim() || null,
      territoires: dests.join(', ').slice(0, 300),
      contact: String(d.get('contact')).trim(),
      mots: mots.slice(0, 400),
      source: source ? source.slice(0, 400) : null,
      message: ('[' + ({ vendeur: 'vendeur du site', visiteur: 'client qui connaît la boutique', annonceur: 'annonceur' }[d.get('nature')] || '') + ']'
        + (String(d.get('message') || '').trim() ? ' ' + String(d.get('message')).trim() : '')).slice(0, 1000)
    };
    try {
      const r = await fetch(API + '/propositions', { method: 'POST',
        headers: { apikey: CLE, Authorization: 'Bearer ' + CLE, 'Content-Type': 'application/json', Prefer: 'return=minimal' },
        body: JSON.stringify(corps) });
      if (!r.ok) throw new Error(r.status);
      f.innerHTML = '<h3>Merci !</h3><p>Votre proposition est bien reçue. Le robot la vérifie dans l’heure ; si quelque chose manque, nous vous écrivons.</p><div class="avis-actions"><button type="button" class="envoyer">Fermer</button></div>';
      f.querySelector('.envoyer').onclick = () => dlg.close();
    } catch (err) {
      etat.textContent = 'Impossible d’envoyer pour le moment. Réessayez plus tard.'; bt.disabled = false;
    }
  });
  dlg.append(f); document.body.append(dlg);
  dlg.addEventListener('close', () => dlg.remove());
  dlg.showModal();
}

function accueil(territoireId) {
  const nomZone = (TERRITOIRES.find(t => t.id === territoireId) || {}).nom || '';
  const versIci = BOUTIQUES.filter(b => statutVers(b, territoireId) === 'confirme').length;

  resume.textContent = '';
  resultats.replaceChildren();

  const bloc = elt('div', '', 'accueil');
  { const h = elt('h2', 'Trouvez les boutiques qui livrent '); h.append(elt('span', 'chez nous', 'chez-nous')); bloc.append(h); }
  bloc.append(elt('p', 'Cherchez un article et choisissez votre destination. '
    + 'Consultez ensuite les conditions de livraison sur chaque fiche.'));

  // Zone de confiance : le message et les chiffres dans un seul bloc
  const conf = elt('div', '', 'confiance');
  const titreConf = elt('h3');
  const bouclier = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  bouclier.setAttribute('viewBox', '0 0 24 24'); bouclier.setAttribute('width', '20'); bouclier.setAttribute('height', '20');
  bouclier.setAttribute('fill', 'none'); bouclier.setAttribute('stroke', 'currentColor'); bouclier.setAttribute('stroke-width', '1.8');
  bouclier.setAttribute('stroke-linejoin', 'round'); bouclier.setAttribute('aria-hidden', 'true');
  bouclier.innerHTML = '<path d="M12 3 5 6v6c0 4.5 3 8 7 9 4-1 7-4.5 7-9V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>';
  titreConf.append(bouclier, document.createTextNode('Des conditions de livraison vérifiées'));
  conf.append(titreConf, elt('p', 'La source et sa date de lecture figurent sur chaque fiche. Le classement ne dépend pas de la rémunération.'));

  const chiffres = elt('div', '', 'chiffres');
  const bloc3 = (n, l, vers) => {
    const d = elt('div'); const sp = elt('span', l);
    if (vers) sp.append(elt('span', ' ' + vers, 'vers'));
    d.append(elt('b', String(n)), sp); return d;
  };
  chiffres.append(territoireId === null
    ? bloc3(BOUTIQUES.filter(b => b.livraisons.some(l => l.statut === 'confirme')).length, 'boutiques confirmées')
    : bloc3(versIci, versIci > 1 ? 'boutiques confirmées' : 'boutique confirmée', versTxt(nomZone)));
  chiffres.append(bloc3(BOUTIQUES.length, 'boutiques dans l’annuaire'));
  chiffres.append(bloc3(TERRITOIRES.length, 'territoires couverts'));
  conf.append(chiffres);
  bloc.append(conf);
  resultats.append(bloc);
  resultats.append(encartPub());
  resultats.append(encartProposer());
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
    // les pages d'essai (xxx.yokalivre.pages.dev) et le poste local ne comptent jamais
    if (/(^|\.)yokalivre\.pages\.dev$/.test(location.hostname) && location.hostname !== 'yokalivre.pages.dev') return;
    if (/^(localhost|127\.0\.0\.1)$/.test(location.hostname)) return;
    fetch(API + '/journal', {
      method: 'POST',
      headers: { apikey: CLE, Authorization: 'Bearer ' + CLE,
                 'Content-Type': 'application/json', Prefer: 'return=minimal' },
      keepalive: true,
      body: JSON.stringify({
        type, terme: terme || null,
        territoire: zone.value !== '' && zone.selectedOptions[0] ? zone.selectedOptions[0].textContent : null,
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
  const territoireId = dest();
  const cat = categorie.value;

  // Rien de demandé : on reste sur l'accueil.
  if (!terme && !cat && !specialisees.checked && !origine.value) {
    accueil(territoireId);
    tracerRoutes();
    return;
  }

  journal('recherche', terme || cat || 'spécialisées');

  let liste = BOUTIQUES.filter(b => !(cat && !(b.categories || []).includes(cat)))
    .filter(b => !origine.value || (origine.value === '__om' ? estOutreMer(b) : b.pays === origine.value))
    .filter(b => !(specialisees.checked && b.type !== 'spécialisée'))
    .map(b => ({ b, score: pertinence(b, terme), doute: catalogueDoute(b, terme), niveau: terme ? niveauMatch(b, terme) : 2 }))
    .filter(x => x.score > 0 && !(terme && horsSujet(x.b, terme)));

  const rang = x => {
    const st = statutVers(x.b, territoireId);
    // Une boutique d'outre-mer qui livre passe devant à pertinence égale (petit bonus, pour ne pas écraser la pertinence).
    const om = estOutreMer(x.b) && st !== 'exclu' ? 3 : 0;
    // Les boutiques qui ne livrent pas tombent toujours en bas.
    if (st === 'exclu') return -100000 + x.score;
    // D'abord la pertinence : une boutique qui contient vraiment le mot cherché
    // (score ≥ 10) passe devant une boutique qui n'a que l'univers en commun,
    // même si celle-ci est confirmée. Ensuite le statut de livraison.
    const niveau = x.score >= 10 ? 20000 : 10000;
    return niveau + (st === 'confirme' ? 1000 : st === 'declare' ? 500 : 0) + om + x.score + bonusAvis(x.b);
  };
  // Ordre : celles qui livrent d'abord (pertinentes, puis « pas sûr »), celles qui ne livrent pas tout en bas
  const nonLivre = x => statutVers(x.b, territoireId) === 'exclu' ? 1 : 0;
  liste.sort((a, b) => (nonLivre(a) - nonLivre(b)) || ((b.niveau > 0) - (a.niveau > 0)) || (b.niveau - a.niveau) || (a.doute - b.doute) || rang(b) - rang(a) || a.b.nom.localeCompare(b.b.nom));
  // Les correspondances précises (niveau > 0) restent affichées ; les suggestions larges
  // (niveau 0) passent derrière un bouton, sauf s'il n'y a rien d'autre.
  const precises = liste.filter(x => x.niveau > 0);
  const suggestions = liste.filter(x => x.niveau === 0);

  const nomZone = (TERRITOIRES.find(t => t.id === territoireId) || {}).nom || '';
  const base = precises.length ? precises : liste;
  const confirmees = base.filter(x => statutVers(x.b, territoireId) === 'confirme').length;
  resume.replaceChildren();
  if (liste.length) {
    const h = elt('h2', '', 'titre-liste');
    h.append(icone('boutique-specialisee'), document.createTextNode('Boutiques qui livrent ' + lieuTxt(nomZone)));
    resume.append(h);
    const n = base.length, c = confirmees;
    const quoi = precises.length ? 'boutique' + (n > 1 ? 's' : '') : 'suggestion' + (n > 1 ? 's' : '') + ' de catégorie';
    resume.append(elt('p', 'Recherche : ' + (terme || 'tous les univers'), 'sous-titre'));
    resume.append(elt('p', `${n} ${quoi} · ${c} confirmée${c > 1 ? 's' : ''} par une source`, 'compte'));
  }

  resultats.replaceChildren();
  if (!liste.length) {
    const vide = elt('article', '', 'vide');
    if (origine.value && !BOUTIQUES.some(b => b.pays === origine.value)) {
      vide.append(elt('h2', 'Pas encore de boutique référencée en ' + origine.value));
      vide.append(elt('p', 'L’annuaire s’ouvre au monde pays par pays : les boutiques de ce pays qui livrent '
        + versTxt(nomZone) + ' seront ajoutées après vérification. Essayez « Tous les pays » en attendant.', 'note'));
      resultats.append(vide);
      return;
    }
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
  const ajouter = (x) => resultats.append(fiche(x.b, terme, territoireId, x.niveau === 0 || x.doute ? termes(terme) : null));
  if (!precises.length && suggestions.length) {
    // Uniquement des suggestions : on le dit clairement.
    const avis = elt('div', '', 'suggestions-seules');
    avis.append(elt('h2', 'Aucune boutique ne cite « ' + terme + ' » dans son catalogue'));
    avis.append(elt('p', 'Voici des boutiques de la même catégorie qui livrent peut-être ce produit : à vérifier chez le marchand.', 'note'));
    resultats.append(avis);
    suggestions.forEach(ajouter);
  } else {
    precises.forEach(ajouter);
    if (suggestions.length) {
      const bloc = elt('div', '', 'voir-aussi');
      const bouton = elt('button', 'Voir aussi les boutiques de cette catégorie (' + suggestions.length + ')', 'secondaire');
      bouton.type = 'button'; bouton.setAttribute('aria-expanded', 'false');
      const zoneSugg = elt('div', '', 'suggestions'); zoneSugg.hidden = true;
      bouton.addEventListener('click', () => {
        const ouvert = zoneSugg.hidden;
        if (ouvert && !zoneSugg.children.length) {
          zoneSugg.append(elt('p', 'Elles sont dans la même catégorie, mais leur catalogue ne cite pas ce produit précis. À vérifier chez le marchand.', 'compte'));
          for (const x of suggestions) zoneSugg.append(fiche(x.b, terme, territoireId, termes(terme)));
          tracerRoutes();
        }
        zoneSugg.hidden = !ouvert;
        bouton.setAttribute('aria-expanded', String(ouvert));
        bouton.textContent = ouvert ? 'Masquer les boutiques de cette catégorie' : 'Voir aussi les boutiques de cette catégorie (' + suggestions.length + ')';
      });
      bloc.append(bouton);
      resultats.append(bloc, zoneSugg);
    }
  }
  // Lien vers la page du rayon (existe seulement si une boutique confirmée vers ce territoire y figure)
  const terrChoisi = TERRITOIRES.find(t => t.id === territoireId);
  if (terrChoisi && liste.length) {
    const sl = SLUGS_TERR[terrChoisi.nom] || slugTxt(terrChoisi.nom);
    const cat1 = (liste[0].b.categories || []).find(c => slugTxt(c)
      && BOUTIQUES.some(b => statutVers(b, territoireId) === 'confirme' && (b.categories || []).includes(c)));
    if (cat1) {
      const lien = elt('a', 'Voir aussi les boutiques de la catégorie « ' + cat1 + ' »', 'voir-categorie');
      lien.href = '/' + sl + '/' + slugTxt(cat1);
      lien.append(document.createTextNode(' ›'));
      resultats.append(lien);
    }
  }
  resultats.append(encartPub());
  tracerRoutes();
}


/* Drapeaux : fichiers SVG hébergés avec le site (dossier drapeaux/),
   pas d'emoji (Windows ne les affiche pas) ni de service tiers. */
const PAYS_CODES = { france: 'fr', 'etats unis': 'us', allemagne: 'de', 'royaume uni': 'gb', espagne: 'es',
  italie: 'it', belgique: 'be', 'pays bas': 'nl', suisse: 'ch', chine: 'cn', canada: 'ca', portugal: 'pt',
  'sint maarten': 'sx' };
function codeDrapeau(nom) {
  // « France (86) », « Allemagne (bientôt) » : le compteur ne fait pas partie du nom.
  const n = propre(String(nom || '').replace(/\s*\([^)]*\)\s*$/, ''));
  for (const [c, mot] of Object.entries(CODES)) if (n.includes(mot)) return c.toLowerCase();
  return PAYS_CODES[n] || '';
}
function drapeau(nom, classe) {
  const c = codeDrapeau(nom);
  if (!c) return null;
  const i = document.createElement('img');
  i.src = 'drapeaux/' + c + '.svg'; i.alt = ''; i.width = 20; i.height = 15; i.className = classe || 'drapeau';
  i.onerror = () => i.remove();
  return i;
}
/* Liste déroulante maison : la liste native ne sait pas afficher d'images.
   Le <select> d'origine reste là (caché) et garde la valeur : tout le reste
   du code continue de lire zone.value / origine.value. */
function majDrapeauSel(select) {
  let cadre = select.parentElement;
  let bouton = cadre.querySelector('.sel-bouton'), liste = cadre.querySelector('.sel-liste');
  if (!bouton) {
    cadre.classList.add('perso');
    bouton = elt('button', '', 'sel-bouton'); bouton.type = 'button';
    bouton.setAttribute('aria-haspopup', 'listbox');
    liste = elt('ul', '', 'sel-liste'); liste.setAttribute('role', 'listbox'); liste.hidden = true;
    select.tabIndex = -1; select.setAttribute('aria-hidden', 'true');
    cadre.append(bouton, liste);
    const fermer = () => { liste.hidden = true; bouton.setAttribute('aria-expanded', 'false'); };
    const ouvrir = () => {
      document.querySelectorAll('.sel-liste').forEach(l => { l.hidden = true; });
      liste.hidden = false; bouton.setAttribute('aria-expanded', 'true');
      // La liste ne doit jamais dépasser de l'écran : on la plafonne à la place disponible,
      // et on l'ouvre vers le haut s'il y a plus de place au-dessus.
      const br = bouton.getBoundingClientRect();
      const bas = innerHeight - br.bottom - 14, haut = br.top - 14;
      if (bas < 240 && haut > bas) {
        liste.style.top = 'auto'; liste.style.bottom = 'calc(100% + 4px)';
        liste.style.maxHeight = Math.min(320, haut) + 'px';
      } else {
        liste.style.top = ''; liste.style.bottom = '';
        liste.style.maxHeight = Math.min(320, Math.max(160, bas)) + 'px';
      }
      const cur = liste.querySelector('[aria-selected="true"]'); if (cur) cur.scrollIntoView({ block: 'nearest' });
    };
    bouton.onclick = () => liste.hidden ? ouvrir() : fermer();
    const choisir = li => { select.value = li.dataset.v; fermer(); select.dispatchEvent(new Event('change')); bouton.focus(); };
    liste.onclick = e => { const li = e.target.closest('li'); if (li) choisir(li); };
    bouton.onkeydown = e => {
      const items = [...liste.children];
      if (!['ArrowDown', 'ArrowUp', 'Escape'].includes(e.key)) return;
      e.preventDefault();
      if (e.key === 'Escape') return fermer();
      if (liste.hidden) return ouvrir();
      const i = items.findIndex(l => l.getAttribute('aria-selected') === 'true');
      const n = items[Math.max(0, Math.min(items.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)))];
      if (n) choisir(n), ouvrir();
    };
    document.addEventListener('click', e => { if (!cadre.contains(e.target)) fermer(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') fermer(); });
  }
  const garnir = (el, opt) => {
    el.replaceChildren();
    const d = opt.value === '' ? null : drapeau(opt.textContent);
    if (d) el.append(d);
    el.append(elt('span', opt.textContent));
  };
  garnir(bouton, select.selectedOptions[0] || { value: '', textContent: '' });
  bouton.append(elt('span', '', 'sel-fleche'));
  liste.replaceChildren();
  for (const opt of select.options) {
    const li = elt('li', '', 'sel-option'); li.dataset.v = opt.value; li.setAttribute('role', 'option');
    li.setAttribute('aria-selected', String(opt.value === select.value));
    garnir(li, opt); liste.append(li);
  }
}

/* Destination : celle que le visiteur a déjà choisie, sinon son lieu
   (pays donné par Cloudflare), sinon rien. Jamais la Martinique par défaut. */
const CODES = { MQ: 'martinique', GP: 'guadeloupe', GF: 'guyane', RE: 'reunion', YT: 'mayotte',
  PM: 'saint pierre', BL: 'saint barthelemy', MF: 'saint martin', WF: 'wallis',
  PF: 'polynesie', NC: 'caledonie' };
function memoriserDest() {
  try { zone.value === '' ? localStorage.removeItem('yoka_dest') : localStorage.setItem('yoka_dest', zone.value); } catch (e) {}
}
const SLUGS_TERR = { 'Martinique': 'martinique', 'Guadeloupe': 'guadeloupe', 'Guyane': 'guyane', 'La Réunion': 'reunion',
  'Mayotte': 'mayotte', 'Saint-Martin': 'saint-martin', 'Saint-Barthélemy': 'saint-barthelemy',
  'Saint-Pierre-et-Miquelon': 'saint-pierre-et-miquelon', 'Polynésie française': 'polynesie-francaise',
  'Nouvelle-Calédonie': 'nouvelle-caledonie', 'Wallis-et-Futuna': 'wallis-et-futuna' };
const slugTxt = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
  .replace(/&/g, ' ').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
/* Venu d'une page /martinique ou /martinique/auto : l'adresse porte ?d=martinique&u=auto,
   la destination (et le rayon) sont alors déjà choisis à l'arrivée. */
const ARRIVEE = (() => { try { return new URLSearchParams(location.search); } catch (e) { return new URLSearchParams(''); } })();
async function choisirDestination() {
  const voulue = ARRIVEE.get('d');
  const tv = voulue && TERRITOIRES.find(x => (SLUGS_TERR[x.nom] || slugTxt(x.nom)) === voulue);
  if (tv) { zone.value = String(tv.id); memoriserDest(); return; }
  let id = null;
  try { id = localStorage.getItem('yoka_dest'); } catch (e) {}
  if (id === null || !TERRITOIRES.some(t => String(t.id) === id)) {
    id = null;
    try {
      const r = await fetch('/lieu');
      const { pays } = r.ok ? await r.json() : {};
      const mot = CODES[pays];
      const t = mot && TERRITOIRES.find(x => propre(x.nom).includes(mot));
      if (t) id = String(t.id);
    } catch (e) { /* hors Cloudflare : pas de détection */ }
  }
  if (id !== null) zone.value = id;
}

document.addEventListener('click', e => { if (e.target && e.target.closest && e.target.closest('#proposer, .proposer-lien')) { e.preventDefault(); ouvrirProposition(); } });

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
    // Site en panne à 3 contrôles de suite (robot quotidien) : retiré de l'affichage
    BOUTIQUES = bout.filter(b => !((b.lien_echecs || 0) >= 3)).map(b => ({ ...b, livraisons: parBoutique.get(b.id) || [] }));
    try {
      const av = await lire('/avis?select=boutique_id,note,recu,delai_jours,commentaire,cree_le&valide=eq.true&order=cree_le.desc');
      for (const a of av) { if (!AVIS.has(a.boutique_id)) AVIS.set(a.boutique_id, []); AVIS.get(a.boutique_id).push(a); }
    } catch (e) { /* pas d'avis pour l'instant : le site fonctionne sans */ }

    for (const t of TERRITOIRES) zone.add(new Option(t.nom, t.id));
    // Les pays où l'on vise des boutiques, même avant d'en avoir : le site est mondial.
    const PAYS_VISES = ['France', 'Allemagne', 'Royaume-Uni', 'États-Unis', 'Espagne', 'Italie', 'Belgique',
      'Pays-Bas', 'Suisse', 'Canada', 'Portugal', 'Chine'];
    const nb = p => BOUTIQUES.filter(b => b.pays === p).length;
    const noms = new Set([...TERRITOIRES.map(t => t.nom), ...ILES_VOISINES]);
    const pays = [...new Set([...PAYS_VISES, ...BOUTIQUES.map(b => b.pays).filter(Boolean)])]
      .filter(p => !noms.has(p))
      .sort((a, b) => nb(b) - nb(a) || a.localeCompare(b));
    // Les boutiques installées outre-mer sont rangées à part, avec un choix « toutes ».
    const om = [...new Set(BOUTIQUES.map(b => b.pays).filter(p => noms.has(p)))].sort((a, b) => a.localeCompare(b));
    if (om.length) {
      const g = document.createElement('optgroup');
      g.label = 'Depuis les îles';
      g.append(new Option('Toutes les boutiques des îles (' + BOUTIQUES.filter(estOutreMer).length + ')', '__om'));
      for (const p of om) g.append(new Option(p + ' (' + nb(p) + ')', p));
      origine.append(g);
    }
    // Chaque pays avec son nombre de boutiques ; ceux qui n'en ont pas encore
    // restent choisissables mais à la fin, marqués « bientôt ».
    const gp = document.createElement('optgroup');
    gp.label = 'Pays';
    for (const p of pays.filter(x => nb(x) > 0)) gp.append(new Option(p + ' (' + nb(p) + ')', p));
    origine.append(gp);
    const vides = pays.filter(x => nb(x) === 0);
    if (vides.length) {
      const gb = document.createElement('optgroup');
      gb.label = 'Bientôt';
      for (const p of vides) gb.append(new Option(p + ' (bientôt)', p));
      origine.append(gb);
    }
    if (origine.options[0] && origine.options[0].value === '') origine.options[0].textContent = 'Tous les pays (' + BOUTIQUES.length + ')';
    await choisirDestination();
    majDrapeauSel(zone); majDrapeauSel(origine);
    journal('visite');
    monterOrbite();
    const cats = [...new Set(BOUTIQUES.flatMap(b => b.categories || []))].sort((a, b) => a.localeCompare(b));
    for (const c of cats) categorie.add(new Option(c + ' (' + BOUTIQUES.filter(b => (b.categories || []).includes(c)).length + ')', c));
    const rayon = ARRIVEE.get('u');
    const cv = rayon && cats.find(c => slugTxt(c) === rayon);
    if (cv) categorie.value = cv;

    const ex = document.getElementById('exemples');
    // Exemples cliquables pris dans plusieurs univers (chacun donne des résultats vérifiés).
    for (const e of ['pneu', 'robe', 'iphone', 'voiture rc', 'lego', 'plaquette de frein']) {
      const btn = elt('button', e); btn.type = 'button';
      btn.onclick = () => { q.value = e; afficher(); };
      ex.append(btn);
    }
    // Recherche partageable : /?q=durite+turbo&d=martinique
    if (ARRIVEE.get('q')) q.value = ARRIVEE.get('q').slice(0, 120);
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
zone.onchange = () => { memoriserDest(); majDrapeauSel(zone); afficher(); };
origine.onchange = () => { majDrapeauSel(origine); afficher(); };
specialisees.onchange = afficher;
demarrer().then(() => { if (ARRIVEE.get('proposer') === '1') ouvrirProposition(); });


/* ---------------------------------------------------------------
   Vol de l'avion : il part de son point d'attache, va survoler une
   île tirée au hasard (jamais deux fois la même d'affilée), puis
   revient, et ainsi de suite. Les coordonnées sont celles de l'image
   du bandeau (1600 × 500) ; on les convertit selon la largeur affichée.
   --------------------------------------------------------------- */
(function volAvion() {
  const avion = document.querySelector('#orbit .avion');
  const cadre = document.getElementById('orbit');
  if (!avion || !cadre || !avion.animate) return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  const REF = { x: 482, y: 162 };                            // où l'image de l'avion est posée
  const BASE = { x: 797, y: 259, k: 0.22, globe: true };    // le globe : il en part et y revient
  const ILES = [
    { x: 145,  y: 168 }, { x: 241,  y: 318 },               // à gauche du globe
    { x: 1264, y: 160 }, { x: 1371, y: 318 }, { x: 1466, y: 232 },  // à droite
  ].map(p => ({ ...p, k: 0.5 }));

  let ici = { ...BASE, sens: 1 };
  avion.style.transform = pose(BASE, 1, 0);   // l'avion attend dans le globe
  avion.style.opacity = 0;
  let derniere = -1;
  const attendre = ms => new Promise(r => setTimeout(r, ms));

  function pose(p, sens, angle) {
    const f = cadre.clientWidth / 1600;
    return `translate(${(p.x - REF.x) * f}px, ${(p.y - REF.y) * f}px) rotate(${angle}deg) scale(${sens * p.k}, ${p.k})`;
  }

  async function voler(vers) {
    const dx = vers.x - ici.x, dy = vers.y - ici.y;
    const sens = Math.abs(dx) < 20 ? ici.sens : Math.sign(dx);
    const incl = Math.max(-14, Math.min(14, Math.atan2(dy, Math.abs(dx) || 1) * 180 / Math.PI));
    const angle = incl * sens;
    const mi = { x: (ici.x + vers.x) / 2, y: Math.min(ici.y, vers.y) - 50, k: (ici.k + vers.k) / 2 };
    const duree = 2600 + Math.random() * 1400;
    const a = avion.animate([
      { transform: pose(ici, ici.sens, 0), opacity: ici.globe ? 0 : 1 },
      { transform: pose(ici, sens, 0), opacity: 1, offset: .14, easing: 'ease-in-out' },
      { transform: pose(mi, sens, angle), opacity: 1, offset: .55 },
      { transform: pose(vers, sens, 0), opacity: vers.globe ? 0 : 1, offset: 1 },
    ], { duration: duree, easing: 'cubic-bezier(.45,.05,.4,1)', fill: 'forwards' });
    await a.finished;
    avion.style.transform = pose(vers, sens, 0);
    avion.style.opacity = vers.globe ? 0 : 1;
    a.cancel();
    ici = { ...vers, sens };
  }

  (async function boucle() {
    await attendre(2200);                                    // après l'apparition en fondu
    for (;;) {
      let i;
      do { i = Math.floor(Math.random() * ILES.length); } while (i === derniere);
      derniere = i;
      await voler(ILES[i]);
      await attendre(900 + Math.random() * 900);             // il survole l'île
      await voler(BASE);                                     // retour vers le globe
      await attendre(1200 + Math.random() * 1200);
    }
  })();
})();


/* Panneau « Affiner » : toujours ouvert sur ordinateur, replié sur téléphone. */
(function affiner() {
  const d = document.querySelector('.affiner');
  if (!d || !window.matchMedia) return;
  const mq = window.matchMedia('(max-width:860px)');
  const maj = () => { d.open = !mq.matches; };
  maj();
  mq.addEventListener ? mq.addEventListener('change', maj) : mq.addListener(maj);
})();
