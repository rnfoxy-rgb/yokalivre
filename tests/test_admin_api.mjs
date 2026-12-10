// node tests/test_admin_api.mjs — Function d'administration avec une base simulée (aucun accès réseau).
import { onRequestPost } from '../functions/api/admin.js';
import assert from 'node:assert/strict';

const base = { lots_decouverte: [], decouvertes: [], boutiques: [{ id: 7 }], livraisons: [], preuves_livraison: [] };
const appels = [];
globalThis.fetch = async (url, o = {}) => {
  appels.push([o.method, url]);
  if (url.startsWith('https://api.github.com')) return new Response(null, { status: Number(globalThis.GH || 204) });
  const m = url.match(/rest\/v1\/([a-z_]+)(?:\?(.*))?$/); const table = m[1]; const qs = new URLSearchParams(m[2] || '');
  const corps = o.body ? JSON.parse(o.body) : null;
  if (o.method === 'POST') { const l = { id: base[table].length + 100, ...corps }; base[table].push(l); return new Response(JSON.stringify([l]), { status: 201 }); }
  if (o.method === 'PATCH') { base[table].filter(r => qs.get('id') === 'eq.' + r.id).forEach(r => Object.assign(r, corps)); return new Response(null, { status: 204 }); }
  let rows = base[table];
  for (const [k, v] of qs) if (v.startsWith('eq.')) rows = rows.filter(r => String(r[k]) === v.slice(3));
  return new Response(JSON.stringify(rows), { status: 200 });
};
const appel = (corps, env, jeton = 'secret') => onRequestPost({ request: new Request('https://x/api/admin', { method: 'POST', headers: { 'x-admin-token': jeton }, body: JSON.stringify(corps) }), env }).then(r => r.json());
const ENV = { ADMIN_TOKEN: 'secret', SUPABASE_SERVICE_KEY: 'sb_secret_test' };

// configuration manquante -> message, pas de plantage
assert.match((await appel({ action: 'etat' }, {})).message, /ADMIN_TOKEN, SUPABASE_SERVICE_KEY/);
// mauvais jeton
assert.equal((await appel({ action: 'etat' }, ENV, 'faux')).ok, false);
// lancer : valide les entrées, enregistre un lot
assert.equal((await appel({ action: 'lancer', territoire_id: 99, langues: ['fr'] }, ENV)).ok, false);
assert.equal((await appel({ action: 'lancer', territoire_id: 0, langues: [] }, ENV)).ok, false);
let r = await appel({ action: 'lancer', territoire_id: 0, categorie: 'Auto', langues: ['fr', 'en', 'xx'] }, ENV);
assert.equal(r.ok, true); assert.deepEqual(base.lots_decouverte[0].langues, ['fr', 'en']);
assert.match(r.message, /prochain passage horaire/);
r = await appel({ action: 'lancer', territoire_id: 0, langues: ['fr'] }, { ...ENV, GITHUB_TOKEN: 't' }); assert.match(r.message, /robot lancé/);
globalThis.GH = 403; r = await appel({ action: 'lancer', territoire_id: 0, langues: ['fr'] }, { ...ENV, GITHUB_TOKEN: 't' });
assert.equal(r.ok, true); assert.match(r.message, /n’a pas pu être lancé \(GitHub 403\)/);
// valider une nouvelle boutique : refus sans pays, puis ajout + preuve
base.decouvertes.push({ id: 1, statut: 'a_valider', site: 'https://nouvelle.test', hote: 'nouvelle.test', nom: 'Nouvelle', boutique_id: null, categories: ['Auto'],
  destinations: { 0: { statut: 'confirme', preuve_url: 'https://nouvelle.test/shipping', extrait: 'We deliver to Martinique', verifie_le: '2026-12-10', restrictions: [] }, 9: { statut: 'exclu', preuve_url: 'u', extrait: 'e' } } });
assert.match((await appel({ action: 'valider', id: 1, territoires: [0] }, ENV)).message, /pays d’expédition/);
assert.match((await appel({ action: 'valider', id: 1, territoires: [9], pays: 'Japon' }, ENV)).message, /exclue/);
r = await appel({ action: 'valider', id: 1, territoires: [0], pays: 'Japon' }, ENV);
assert.equal(r.ok, true);
assert.equal(base.boutiques.at(-1).url, 'https://nouvelle.test');
assert.deepEqual(base.livraisons.at(-1), { id: base.livraisons.at(-1).id, boutique_id: r.boutique_id, territoire_id: 0, statut: 'confirme' });
assert.equal(base.preuves_livraison.length, 1); assert.equal(base.decouvertes[0].statut, 'valide');
// ajout d'une destination à une fiche existante ; une destination « déclarée » n'est jamais écrasée
base.livraisons.push({ id: 1, boutique_id: 7, territoire_id: 8, statut: 'declare' });
base.decouvertes.push({ id: 2, statut: 'a_valider', site: 'https://a.test', hote: 'a.test', boutique_id: 7, destinations: { 4: { statut: 'confirme', preuve_url: 'p', extrait: 'e' }, 8: { statut: 'confirme', preuve_url: 'p', extrait: 'e' } } });
r = await appel({ action: 'valider', id: 2, territoires: [4, 8] }, ENV);
assert.equal(r.ok, true); assert.match(r.message, /destination 8 existe avec le statut « declare »/);
assert.equal(base.livraisons.filter(l => l.boutique_id === 7 && l.territoire_id === 4).length, 1);
assert.equal(base.livraisons.find(l => l.territoire_id === 8).statut, 'declare');
// base en erreur -> message
globalThis.fetch = async () => new Response('{"message":"permission denied"}', { status: 401 });
assert.match((await appel({ action: 'etat' }, ENV)).message, /Base de données : 401 permission denied/);
console.log('API admin : tous les tests passent');
