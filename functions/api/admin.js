// Cloudflare Pages Function — API de l'administration « Découverte de boutiques ».
// Tourne côté serveur : la clé Supabase « service_role » et le jeton d'accès ne sont jamais
// envoyés au navigateur. Variables à définir dans Pages > Settings > Variables (secrets) :
//   ADMIN_TOKEN           mot de passe d'accès, choisi par Romain
//   SUPABASE_SERVICE_KEY  clé service_role (la même que le secret GitHub)
//   GITHUB_TOKEN          (facultatif) pour lancer le robot tout de suite ; sans lui, le lot
//                         est traité au prochain passage horaire du robot
//   SUPABASE_URL          (facultatif) pour pointer vers une base de test
// Tout problème de configuration est renvoyé comme message lisible dans l'administration.
// Cette fonction n'est utilisée que par l'administration : la recherche publique et le
// formulaire « Proposer un site » ne passent jamais par ici.

const SUPABASE = 'https://mhjwzcftxcbkgoclxvtp.supabase.co';
const REPO = 'rnfoxy-rgb/yokalivre';
const LANGUES = ['fr', 'en', 'de', 'es', 'it', 'nl', 'pt', 'ja'];

const rep = (o, s = 200) => new Response(JSON.stringify(o), {
  status: s, headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });

const egal = (a, b) => {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
};

async function sb(env, methode, chemin, corps, entetes = {}) {
  const base = env.SUPABASE_URL || SUPABASE;
  const r = await fetch(`${base}/rest/v1/${chemin}`, {
    method: methode,
    headers: { apikey: env.SUPABASE_SERVICE_KEY, 'content-type': 'application/json', ...(env.SUPABASE_SERVICE_KEY.startsWith('sb_') ? {} : { authorization: 'Bearer ' + env.SUPABASE_SERVICE_KEY }), ...entetes },
    body: corps === undefined ? undefined : JSON.stringify(corps),
  });
  const texte = await r.text();
  let data = null; try { data = texte ? JSON.parse(texte) : null; } catch { data = texte; }
  if (!r.ok) throw new Error(`Base de données : ${r.status} ${typeof data === 'string' ? data : (data && data.message) || ''}`.trim());
  return data;
}

export async function onRequestPost({ request, env }) {
  try {
    const manque = ['ADMIN_TOKEN', 'SUPABASE_SERVICE_KEY'].filter(k => !env[k]);
    if (manque.length) return rep({ ok: false, message: 'Configuration serveur incomplète : variable(s) manquante(s) dans Cloudflare Pages : ' + manque.join(', ') + '.' }, 200);
    let q;
    try { q = await request.json(); } catch { return rep({ ok: false, message: 'Requête illisible.' }, 400); }
    if (!egal(request.headers.get('x-admin-token') || '', env.ADMIN_TOKEN)) return rep({ ok: false, message: 'Jeton d’accès refusé.' }, 401);

    if (q.action === 'etat') {
      const lots = await sb(env, 'GET', 'lots_decouverte?select=*&order=id.desc&limit=10');
      const decouvertes = await sb(env, 'GET', 'decouvertes?select=*&statut=eq.a_valider&order=id.desc&limit=100');
      return rep({ ok: true, lots, decouvertes });
    }

    if (q.action === 'lancer') {
      const t = Number(q.territoire_id);
      if (!Number.isInteger(t) || t < 0 || t > 10) return rep({ ok: false, message: 'Territoire invalide.' });
      const langues = (Array.isArray(q.langues) ? q.langues : []).filter(l => LANGUES.includes(l));
      if (!langues.length) return rep({ ok: false, message: 'Choisis au moins une langue.' });
      const categorie = typeof q.categorie === 'string' && q.categorie.trim() ? q.categorie.trim().slice(0, 40) : null;
      const [lot] = await sb(env, 'POST', 'lots_decouverte', { territoire_id: t, categorie, langues }, { prefer: 'return=representation' });
      let message = 'Lot enregistré : il sera traité au prochain passage horaire du robot.';
      if (env.GITHUB_TOKEN) {
        const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/inscriptions.yml/dispatches`, {
          method: 'POST',
          headers: { authorization: 'Bearer ' + env.GITHUB_TOKEN, accept: 'application/vnd.github+json', 'user-agent': 'yokalivre-admin' },
          body: JSON.stringify({ ref: 'main', inputs: { mode: 'decouverte' } }),
        });
        message = r.status === 204 ? 'Lot enregistré et robot lancé : le résultat apparaît ici dans 1 à 3 minutes.'
          : `Lot enregistré, mais le robot n’a pas pu être lancé (GitHub ${r.status}) : il sera traité au prochain passage horaire.`;
      }
      return rep({ ok: true, lot, message });
    }

    if (q.action === 'rejeter') {
      await sb(env, 'PATCH', `decouvertes?id=eq.${Number(q.id)}`, { statut: 'rejete', traite_le: new Date().toISOString() });
      return rep({ ok: true, message: 'Proposition rejetée.' });
    }

    if (q.action === 'valider') {
      const id = Number(q.id);
      const [dec] = await sb(env, 'GET', `decouvertes?select=*&id=eq.${id}&statut=eq.a_valider`);
      if (!dec) return rep({ ok: false, message: 'Proposition introuvable ou déjà traitée.' });
      const choisis = (Array.isArray(q.territoires) ? q.territoires : []).map(String)
        .filter(t => dec.destinations && dec.destinations[t]);
      if (!choisis.length) return rep({ ok: false, message: 'Aucune destination choisie.' });
      const exclus = choisis.filter(t => dec.destinations[t].statut === 'exclu');
      if (exclus.length) return rep({ ok: false, message: 'Une destination exclue par la boutique ne peut pas être ajoutée.' });

      let boutiqueId = dec.boutique_id;
      if (!boutiqueId) {
        const pays = typeof q.pays === 'string' ? q.pays.trim().slice(0, 60) : '';
        if (!pays) return rep({ ok: false, message: 'Nouvelle boutique : indique son pays d’expédition (champ « Pays »).' });
        const preuve = dec.destinations[choisis[0]].preuve_url;
        const [b] = await sb(env, 'POST', 'boutiques', {
          nom: (q.nom || dec.nom || dec.hote).toString().trim().slice(0, 80), url: dec.site, pays,
          type: 'spécialisée', categories: dec.categories || [], mots_cles: '', source: preuve || null,
          verifie_le: new Date().toISOString().slice(0, 10), recherche_url: null, hors_tva: false, exclu: false, sur_place: false,
        }, { prefer: 'return=representation' });
        boutiqueId = b.id;
      }
      const dejaLa = await sb(env, 'GET', `livraisons?select=territoire_id,statut&boutique_id=eq.${boutiqueId}`);
      const notes = [];
      for (const t of choisis) {
        const x = dec.destinations[t];
        const ligne = dejaLa.find(l => String(l.territoire_id) === t);
        if (ligne && ligne.statut === 'confirme') { notes.push(`destination ${t} déjà confirmée`); }
        else if (ligne) { notes.push(`destination ${t} existe avec le statut « ${ligne.statut} » : à passer en « confirme » à la main dans Supabase (la clé du robot ne modifie pas les fiches existantes)`); continue; }
        else await sb(env, 'POST', 'livraisons', { boutique_id: boutiqueId, territoire_id: Number(t), statut: 'confirme' }, { prefer: 'return=minimal' });
        await sb(env, 'POST', 'preuves_livraison?on_conflict=boutique_id,territoire_id', {
          boutique_id: boutiqueId, territoire_id: Number(t), statut: 'confirme', preuve_url: x.preuve_url, extrait: x.extrait,
          verifie_le: x.verifie_le, restrictions: x.restrictions || [],
        }, { prefer: 'resolution=merge-duplicates,return=minimal' });
      }
      await sb(env, 'PATCH', `decouvertes?id=eq.${id}`, { statut: 'valide', boutique_id: boutiqueId, traite_le: new Date().toISOString() });
      return rep({ ok: true, message: 'Ajouté à l’annuaire' + (notes.length ? ' — ' + notes.join(' ; ') : '') + '.', boutique_id: boutiqueId });
    }
    return rep({ ok: false, message: 'Action inconnue.' }, 400);
  } catch (e) {
    return rep({ ok: false, message: 'Erreur : ' + (e && e.message ? e.message : String(e)) }, 200);
  }
}

export function onRequest() { return rep({ ok: false, message: 'Méthode non autorisée.' }, 405); }
