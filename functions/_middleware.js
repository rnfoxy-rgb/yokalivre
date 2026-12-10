// Fichiers de travail du dépôt (robots, scripts, notes) : jamais servis au public.
const PRIVE = /^\/+(robot\/|\.github\/|README\.md|avis\.sql|functions\/|migrations\/)/i;
// Une seule adresse officielle : yokalivre.fr. Les autres y renvoient (301).
// Les aperçus de branche (xxx.yokalivre.pages.dev) restent accessibles.
const VERS_FR = new Set(['yokalivre.com', 'www.yokalivre.com', 'www.yokalivre.fr', 'yokalivre.pages.dev']);
export async function onRequest({ request, next }) {
  const url = new URL(request.url);
  if (VERS_FR.has(url.hostname)) {
    return Response.redirect('https://yokalivre.fr' + url.pathname + url.search, 301);
  }
  let chemin = url.pathname;
  try { chemin = decodeURIComponent(chemin); } catch (e) { /* adresse mal formée : testée telle quelle */ }
  if (PRIVE.test(url.pathname) || PRIVE.test(chemin)) return new Response('Introuvable', { status: 404 });
  return next();
}
