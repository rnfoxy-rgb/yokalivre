import { charger, pageUnivers, reponseHtml } from '../_lib/pages.js';
export async function onRequest({ params, next }) {
  let data;
  try { data = await charger(); } catch (e) { return next(); }
  const html = pageUnivers(data, params.territoire, params.univers);
  return html ? reponseHtml(html) : next();
}
