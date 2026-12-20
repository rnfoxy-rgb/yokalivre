import { charger, pageLivraisonDom, reponseHtml } from './_lib/pages.js';
export async function onRequest({ next }) {
  let data;
  try { data = await charger(); } catch (e) { return next(); }
  return reponseHtml(pageLivraisonDom(data));
}
