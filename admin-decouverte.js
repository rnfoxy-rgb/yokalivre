// Administration — découverte de boutiques. Outil indépendant : s'il plante ou si le serveur
// n'est pas configuré, il l'écrit ici et rien d'autre (statistiques, site public, formulaire) ne change.
(function () {
  const racine = document.getElementById('decouverte');
  if (!racine) return;
  const TERR = ['Martinique', 'Guadeloupe', 'Guyane', 'La Réunion', 'Mayotte', 'Saint-Martin', 'Saint-Barthélemy',
    'Saint-Pierre-et-Miquelon', 'Polynésie française', 'Nouvelle-Calédonie', 'Wallis-et-Futuna'];
  const LANGUES = [['fr', 'Français'], ['en', 'Anglais'], ['de', 'Allemand'], ['es', 'Espagnol'], ['it', 'Italien'],
    ['nl', 'Néerlandais'], ['pt', 'Portugais'], ['ja', 'Japonais']];
  const CATEGORIES = ['Pièces', 'Auto', 'Moto', 'Mode & Vêtements', 'Jouets & Enfants', 'Électronique', 'Informatique',
    'Téléphonie', 'Beauté', 'Sport', 'Loisirs', 'Modélisme'];
  const STATUTS = { confirme: 'Confirmé', a_verifier: 'À vérifier', exclu: 'Exclu par la boutique', aucune_preuve: 'Aucune preuve' };

  const e = (tag, texte, classe) => { const x = document.createElement(tag); if (texte != null) x.textContent = texte; if (classe) x.className = classe; return x; };
  const lien = (url, texte) => {
    if (!/^https?:\/\//i.test(url || '')) return e('span', texte || '—');
    const a = e('a', texte || url); a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a;
  };
  const jeton = () => { try { return sessionStorage.getItem('yoka_admin') || ''; } catch { return ''; } };

  async function api(corps) {
    let r;
    try {
      r = await fetch('/api/admin', { method: 'POST', headers: { 'content-type': 'application/json', 'x-admin-token': jeton() }, body: JSON.stringify(corps) });
    } catch (x) { return { ok: false, message: 'Serveur injoignable : ' + (x && x.message ? x.message : x) }; }
    try { return await r.json(); }
    catch { return { ok: false, message: 'Le serveur de l’administration ne répond pas (réponse ' + r.status + '). Il n’est peut-être pas encore publié ou configuré.' }; }
  }

  const style = e('style', `
    #decouverte{margin-top:34px;max-width:900px}
    #decouverte .zone{background:var(--fiche);border:1px solid var(--bordure);border-radius:12px;padding:14px 16px;margin:10px 0}
    #decouverte label{display:inline-block;margin:4px 14px 4px 0;font-size:.92rem}
    #decouverte select,#decouverte input[type=text],#decouverte input[type=password]{font:inherit;padding:6px 8px;border:1px solid var(--bordure);border-radius:8px;background:var(--page);color:var(--texte)}
    #decouverte button{font:inherit;padding:7px 14px;border-radius:8px;border:0;background:var(--bouton);color:#fff;cursor:pointer;margin:4px 6px 4px 0}
    #decouverte button.second{background:transparent;color:var(--texte);border:1px solid var(--bordure)}
    #decouverte .msg{padding:10px 14px;border-radius:10px;margin:10px 0;background:var(--doute-fond)}
    #decouverte table{max-width:none;margin:8px 0}
    #decouverte td,#decouverte th{vertical-align:top}
    #decouverte .petit{font-size:.82rem;color:var(--texte-doux)}
    #decouverte .st-confirme{color:#1b7a3a;font-weight:600}#decouverte .st-exclu{color:#b3261e;font-weight:600}#decouverte .st-a_verifier{color:#9a6700;font-weight:600}
  `);
  document.head.append(style);

  const titre = e('h2', 'Découverte de boutiques');
  const intro = e('p', 'Cherche sur le Web des boutiques qui livrent un territoire, vérifie leurs pages de livraison et te montre la preuve. Rien n’entre dans l’annuaire sans ton accord.', 'petit');
  const message = e('div'); message.setAttribute('aria-live', 'polite');
  const msg = (t, ok) => { message.textContent = ''; if (t) { const m = e('div', t, 'msg'); if (ok) m.style.background = 'var(--fiche)'; message.append(m); } };

  // --- accès
  const zoneAcces = e('div', null, 'zone');
  const champ = e('input'); champ.type = 'password'; champ.placeholder = 'Jeton d’accès administrateur'; champ.autocomplete = 'off'; champ.value = jeton();
  const bAcces = e('button', 'Se connecter');
  zoneAcces.append(e('label', 'Accès : '), champ, bAcces);

  // --- lot
  const zoneLot = e('div', null, 'zone');
  const selT = e('select'); TERR.forEach((n, i) => { const o = e('option', n); o.value = i; selT.append(o); });
  const selC = e('select'); const o0 = e('option', 'Toutes (requêtes générales)'); o0.value = ''; selC.append(o0);
  CATEGORIES.forEach(c => { const o = e('option', c); o.value = c; selC.append(o); });
  const lt = e('label', 'Territoire : '); lt.append(selT);
  const lc = e('label', 'Catégorie (facultative) : '); lc.append(selC);
  const boites = LANGUES.map(([code, nom]) => {
    const cb = e('input'); cb.type = 'checkbox'; cb.value = code; cb.checked = code === 'fr' || code === 'en';
    const l = e('label'); l.append(cb, ' ' + nom); return [cb, l];
  });
  const bLancer = e('button', 'Lancer un lot de recherche');
  const note = e('p', 'Un lot = 12 requêtes SerpApi au maximum et 25 sites vérifiés. Tous les pays d’origine peuvent remonter.', 'petit');
  zoneLot.append(lt, lc, e('br'), ...boites.map(b => b[1]), e('br'), bLancer, note);

  const zoneLots = e('div'); const zoneProps = e('div');
  racine.append(titre, intro, message, zoneAcces, zoneLot, zoneLots, zoneProps);

  function afficheLots(lots) {
    zoneLots.textContent = '';
    zoneLots.append(e('h3', 'Derniers lots'));
    if (!lots.length) { zoneLots.append(e('p', 'Aucun lot pour l’instant.', 'petit')); return; }
    const t = e('table'); const th = e('tr'); ['Lot', 'Territoire', 'Catégorie', 'Langues', 'État', 'Détail'].forEach(h => th.append(e('th', h)));
    t.append(th);
    for (const l of lots) {
      const r = e('tr');
      [l.id, TERR[l.territoire_id] || l.territoire_id, l.categorie || '—', (l.langues || []).join(', '),
        ({ en_attente: 'En attente du robot', en_cours: 'En cours…', termine: 'Terminé', partiel: 'Partiel', erreur: 'Erreur' })[l.statut] || l.statut,
        l.message || '']
        .forEach((v, i) => { const td = e('td', String(v)); if (i === 4 && (l.statut === 'erreur' || l.statut === 'partiel')) td.style.color = '#b3261e'; r.append(td); });
      t.append(r);
    }
    zoneLots.append(t);
  }

  function carte(d) {
    const z = e('div', null, 'zone');
    const tete = e('p'); tete.append(lien(d.site, d.nom || d.hote), e('span', '  ' + d.hote, 'petit'));
    z.append(tete);
    z.append(e('p', d.boutique_id ? 'Boutique déjà dans l’annuaire (fiche n° ' + d.boutique_id + ') : on ajoute une destination.' : 'Nouvelle boutique.', 'petit'));
    if (d.pays_expedition) z.append(e('p', 'Pays d’expédition documenté : ' + d.pays_expedition, 'petit'));
    const cases = {};
    const t = e('table'); const th = e('tr'); ['', 'Destination', 'Statut', 'Extrait de la page', 'Preuve', 'Restrictions', 'Vérifié le'].forEach(h => th.append(e('th', h)));
    t.append(th);
    Object.keys(d.destinations || {}).forEach(k => {
      const x = d.destinations[k]; const r = e('tr');
      const c0 = e('td'); if (x.statut !== 'exclu') { const cb = e('input'); cb.type = 'checkbox'; cb.checked = x.statut === 'confirme'; cases[k] = cb; c0.append(cb); }
      const c3 = e('td'); c3.append(e('q', x.extrait || '—'));
      const c4 = e('td'); c4.append(lien(x.preuve_url, 'page'));
      const c1 = e('td', STATUTS[x.statut] || x.statut, 'st-' + x.statut);
      r.append(c0, e('td', TERR[Number(k)] || k), c1, c3, c4, e('td', (x.restrictions || []).join(' ; ') || '—'), e('td', x.verifie_le || ''));
      t.append(r);
    });
    z.append(t);
    let pays = null;
    if (!d.boutique_id) { pays = e('input'); pays.type = 'text'; pays.placeholder = 'Pays d’expédition (obligatoire)'; pays.value = d.pays_expedition || ''; const l = e('label', 'Pays : '); l.append(pays); z.append(l); }
    const bV = e('button', 'Valider l’ajout');
    const bR = e('button', 'Rejeter', 'second');
    bV.onclick = async () => {
      const tl = Object.keys(cases).filter(k => cases[k].checked);
      if (!tl.length) { msg('Coche au moins une destination à ajouter.'); return; }
      const r = await api({ action: 'valider', id: d.id, territoires: tl.map(Number), pays: pays ? pays.value : undefined, nom: d.nom });
      msg(r.message, r.ok); if (r.ok) charge();
    };
    bR.onclick = async () => { const r = await api({ action: 'rejeter', id: d.id }); msg(r.message, r.ok); if (r.ok) charge(); };
    z.append(bV, bR);
    return z;
  }

  async function charge() {
    if (!jeton()) { msg('Entre ton jeton d’accès pour voir les lots et les propositions.'); return; }
    const r = await api({ action: 'etat' });
    if (!r.ok) { msg(r.message); return; }
    afficheLots(r.lots || []);
    zoneProps.textContent = '';
    zoneProps.append(e('h3', 'Propositions à vérifier (' + (r.decouvertes || []).length + ')'));
    if (!(r.decouvertes || []).length) zoneProps.append(e('p', 'Aucune proposition en attente.', 'petit'));
    (r.decouvertes || []).forEach(d => zoneProps.append(carte(d)));
  }

  bAcces.onclick = () => { try { sessionStorage.setItem('yoka_admin', champ.value.trim()); } catch {} msg(''); charge(); };
  bLancer.onclick = async () => {
    if (!jeton()) { msg('Entre d’abord ton jeton d’accès.'); return; }
    const langues = boites.filter(b => b[0].checked).map(b => b[0].value);
    const r = await api({ action: 'lancer', territoire_id: Number(selT.value), categorie: selC.value || null, langues });
    msg(r.message, r.ok); if (r.ok) charge();
  };
  charge();
  setInterval(() => { if (jeton() && document.visibilityState === 'visible') charge(); }, 60000);
})();
