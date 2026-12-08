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

/* ---------------------------------------------------------------
   Icônes : des SVG au trait qui prennent la couleur du texte
   autour d'eux (currentColor), donc ils suivent le thème.
   --------------------------------------------------------------- */
const ICONES = {
  ok:        'M20 6 9 17l-5-5',
  doute:     'M12 9v4 M12 17h.01 M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z',
  non:       'M18 6 6 18 M6 6l12 12',
  eco:       'M12 1v22 M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6',
  delai:     'M12 6v6l4 2 M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z',
  frais:     'M1 3h15v13H1z M16 8h4l3 3v5h-7z M5.5 18.5a2.5 2.5 0 1 0 0 .01 M18.5 18.5a2.5 2.5 0 1 0 0 .01',
  surplace:  'M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z M12 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',
  source:    'M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6 M15 3h6v6 M10 14 21 3',
  fleche:    'M5 12h14 M12 5l7 7-7 7',
  boutique:  'M3 9h18l-1.5-5h-15z M5 9v11h14V9 M9 20v-6h6v6'
};

function icone(nom, classe) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  if (classe) svg.setAttribute('class', classe);
  for (const d of (ICONES[nom] || '').split(' M').map((x, i) => i ? 'M' + x : x)) {
    if (!d.trim()) continue;
    const p = document.createElementNS(svg.namespaceURI, 'path');
    p.setAttribute('d', d);
    svg.append(p);
  }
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
  titre.append(lien);
  corps.append(titre);

  const pastilles = elt('div', '', 'pastilles');
  const pastille = (texte, classe, ic) => {
    const s = elt('span', '', 'badge' + (classe ? ' ' + classe : ''));
    if (ic) s.append(icone(ic));
    s.append(document.createTextNode(texte));
    pastilles.append(s);
  };
  if (st === 'confirme') pastille('Livraison confirmée', '', 'ok');
  else if (st === 'declare') pastille('Déclarée par la boutique', 'doute', 'doute');
  else if (st === 'exclu') pastille('Ne livre pas ' + nomZone, 'non', 'non');
  else pastille('À vérifier', 'doute', 'doute');
  pastille(b.type === 'spécialisée' ? 'spécialisée' : 'grande enseigne', 'type');
  if (b.hors_tva) pastille('facturé hors TVA', 'eco', 'eco');
  if (b.sur_place) pastille('sur place', 'type', 'surplace');
  if (b.partenaire_verifie) pastille('partenaire vérifié', '');
  corps.append(pastilles);

  // La phrase qui explique, puis le lien vers la preuve
  const quoi = [];
  if (b.delai) quoi.push('Délai : ' + b.delai);
  if (b.frais) quoi.push('Frais de port : ' + b.frais);
  if (b.gratuit_des) quoi.push('Gratuit dès ' + b.gratuit_des);
  if (b.transporteur) quoi.push('Transporteur : ' + b.transporteur);
  if (b.taxes) quoi.push(b.taxes);
  if (quoi.length) corps.append(elt('p', quoi.join(' · '), 'conditions'));

  if (b.source) {
    const s = elt('a', '', 'source');
    s.href = b.source; s.target = '_blank'; s.rel = 'noopener noreferrer';
    s.append(document.createTextNode('Voir la source'), icone('source'));
    const ligne = elt('p', '', 'ligne-source');
    ligne.append(s);
    if (b.verifie_le) {
      ligne.append(elt('span', ' lue le ' + b.verifie_le.split('-').reverse().join('/'), 'note'));
    }
    corps.append(ligne);
  }

  if (b.avertissement) {
    const a = elt('p', '', 'alerte');
    a.append(icone('doute'), document.createTextNode(b.avertissement));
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
  resume.replaceChildren();
  if (liste.length) {
    const h = elt('h2', '', 'titre-liste');
    h.append(icone('boutique'), document.createTextNode('Boutiques qui livrent vers ' + nomZone));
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
