import { charger, pageTerritoire, reponseHtml } from './_lib/pages.js';
// /martinique, /guadeloupe… : tout autre nom d'une seule section (style.css, app.js…) passe au site statique.
export async function onRequest({ params, next }) {
  let data;
  try { data = await charger(); } catch (e) { return next(); }
  const html = pageTerritoire(data, params.territoire);
  return html ? reponseHtml(html) : next();
}
