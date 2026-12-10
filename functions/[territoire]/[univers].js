import { charger, pageUnivers, reponseHtml } from '../_lib/pages.js';
export async function onRequest({ params, next }) {
  let data;
  try { data = await charger(); } catch (e) { return next(); }
  const html = pageUnivers(data, params.territoire, params.univers);
  if (html) return reponseHtml(html);
  // Territoire connu mais rayon inexistant : vraie erreur 404 (pas de page vide indexable).
  if (data.territoires.some(t => t.slug === params.territoire)) {
    return new Response('Page introuvable', { status: 404, headers: { 'content-type': 'text/plain; charset=utf-8' } });
  }
  return next();
}
