import { charger, sitemap } from './_lib/pages.js';
export async function onRequest({ next }) {
  let data;
  try { data = await charger(); } catch (e) { return next(); } // base injoignable : 404 passager, Google réessaiera
  return new Response(sitemap(data), {
    headers: { 'content-type': 'application/xml; charset=utf-8', 'cache-control': 'public, max-age=300, s-maxage=3600' }
  });
}
