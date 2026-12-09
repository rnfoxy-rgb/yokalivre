// Cloudflare Pages Function : renvoie le pays du visiteur (donné par Cloudflare,
// sans cookie ni stockage). Les Outre-mer ont leur propre code pays (MQ, GP, RE…).
export function onRequest({ request }) {
  const pays = (request.cf && request.cf.country) || '';
  return new Response(JSON.stringify({ pays }), {
    headers: { 'content-type': 'application/json', 'cache-control': 'private, no-store' }
  });
}
