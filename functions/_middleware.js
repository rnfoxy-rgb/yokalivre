// Fichiers de travail du dépôt (robots, scripts, notes) : jamais servis au public.
const PRIVE = /^\/(robot\/|\.github\/|README\.md|avis\.sql|functions\/)/i;
export async function onRequest({ request, next }) {
  const chemin = new URL(request.url).pathname;
  if (PRIVE.test(chemin)) return new Response('Introuvable', { status: 404 });
  return next();
}
