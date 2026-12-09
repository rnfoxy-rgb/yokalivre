"""Trouve, pour chaque boutique, l'adresse de SA recherche interne.

Lecture seule : rien n'est écrit en base. Le script teste chaque site et
imprime un rapport + le SQL à appliquer (relu à la main avant).

Une recherche n'est retenue que si elle est testée pour de vrai :
la page répond 200, reste sur le même site, garde le mot dans l'adresse
et affiche ce mot dans la page.
"""
import re
import sys
import urllib.parse

import requests
from bs4 import BeautifulSoup

SUPABASE = "https://mhjwzcftxcbkgoclxvtp.supabase.co"
CLE_PUBLIQUE = "sb_publishable_DafJ7MQeazZQct5PrYRnSA_dS9inKZz"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6"}

NOMS_CHAMP = {"q", "s", "search", "search_query", "query", "k", "keyword", "keywords",
              "recherche", "text", "term", "kw", "_nkw", "searchterm", "w", "motcle"}

# Chemins habituels selon la plateforme (le mot est ajouté à la fin)
GABARITS = [
    "/search?q=",                                   # Shopify et beaucoup d'autres
    "/search?type=product&q=",
    "/?post_type=product&s=",                       # WooCommerce
    "/?s=",                                         # WordPress
    "/recherche?controller=search&s=",              # PrestaShop 1.7+
    "/recherche?controller=search&search_query=",   # PrestaShop 1.6
    "/catalogsearch/result/?q=",                    # Magento
    "/search?controller=search&s=",
    "/recherche?q=",
]


def hote(u):
    return urllib.parse.urlparse(u).netloc.lower().removeprefix("www.")


def boutiques():
    r = requests.get(f"{SUPABASE}/rest/v1/boutiques",
                     params={"select": "id,nom,url,recherche_url,mots_cles", "order": "nom"},
                     headers={"apikey": CLE_PUBLIQUE}, timeout=25)
    r.raise_for_status()
    return r.json()


def mot_test(b):
    for m in (b.get("mots_cles") or []):
        m = (m or "").strip().lower()
        if re.fullmatch(r"[a-zà-ÿ]{4,14}", m):
            return m
    return "cadeau"


def teste(gabarit, site, mot):
    """True si la recherche marche vraiment pour ce mot."""
    url = gabarit + urllib.parse.quote(mot)
    try:
        r = requests.get(url, headers=UA, timeout=20, allow_redirects=True)
    except requests.RequestException:
        return False, "injoignable"
    if r.status_code != 200:
        return False, f"HTTP {r.status_code}"
    if hote(r.url) != hote(site):
        return False, "renvoie ailleurs"
    if mot not in urllib.parse.unquote_plus(r.url).lower():
        return False, "redirige sans le mot"
    page = r.text.lower()
    if re.search(r"page (introuvable|non trouv)|404 not found|error 404", page[:20000]):
        return False, "page 404"
    if page.count(mot) < 2:
        return False, "mot absent de la page"
    return True, "ok"


def depuis_formulaire(html, base):
    """Gabarits tirés des formulaires de recherche de la page d'accueil."""
    sortie = []
    soup = BeautifulSoup(html, "html.parser")
    for f in soup.find_all("form"):
        if (f.get("method") or "get").lower() != "get":
            continue
        champ, caches = None, []
        for i in f.find_all("input"):
            nom = (i.get("name") or "").strip()
            if not nom:
                continue
            t = (i.get("type") or "text").lower()
            if t == "hidden":
                caches.append((nom, i.get("value") or ""))
            elif champ is None and (t == "search" or nom.lower() in NOMS_CHAMP):
                champ = nom
        if not champ:
            continue
        action = urllib.parse.urljoin(base, f.get("action") or base)
        action = action.split("#")[0]
        params = urllib.parse.urlencode([c for c in caches if c[0] != champ])
        sep = "&" if "?" in action else "?"
        g = action + sep + (params + "&" if params else "") + urllib.parse.quote(champ) + "="
        if g not in sortie:
            sortie.append(g)
    return sortie


def cherche(b):
    site = b["url"]
    try:
        r = requests.get(site, headers=UA, timeout=20)
    except requests.RequestException as e:
        return None, f"ACCUEIL INJOIGNABLE ({type(e).__name__})"
    if r.status_code >= 400:
        return None, f"ACCUEIL HTTP {r.status_code}"
    if hote(r.url) != hote(site):
        return None, f"ACCUEIL REDIRIGE vers {hote(r.url)}"
    racine = f"{urllib.parse.urlparse(r.url).scheme}://{urllib.parse.urlparse(r.url).netloc}"
    mot = mot_test(b)
    candidats = depuis_formulaire(r.text, r.url) + [racine + g for g in GABARITS]
    raisons = []
    for g in candidats:
        if not g.startswith("https://") or hote(g) != hote(site):
            continue
        ok, pourquoi = teste(g, site, mot)
        if ok:
            # second mot pour éviter un faux positif
            ok2, _ = teste(g, site, "cadeau" if mot != "cadeau" else "promo")
            return g, f"ok ({mot})" + ("" if ok2 else " — 2e mot non confirmé")
        raisons.append(pourquoi)
    return None, "aucune recherche trouvée (" + ", ".join(sorted(set(raisons))[:4]) + ")"


def sql_texte(s):
    return "'" + s.replace("'", "''") + "'"


def main():
    liste = boutiques()
    seulement_vides = "--tout" not in sys.argv
    sql, sans, casses = [], [], []
    for b in liste:
        if seulement_vides and b.get("recherche_url"):
            print(f"= {b['nom']}: déjà {b['recherche_url']}")
            continue
        g, info = cherche(b)
        print(f"{'+' if g else '-'} {b['nom']} [{b['url']}]: {g or ''} {info}", flush=True)
        if g:
            sql.append(f"update boutiques set recherche_url={sql_texte(g)} where id={b['id']};")
        elif info.startswith("ACCUEIL"):
            casses.append(f"{b['nom']} — {b['url']} — {info}")
        else:
            sans.append(b["nom"])
    print("\n===== ACCUEILS EN PANNE =====")
    print("\n".join(casses) or "aucun")
    print(f"\n===== SANS RECHERCHE ({len(sans)}) =====")
    print(", ".join(sans))
    print(f"\n===== SQL ({len(sql)}) =====")
    print("\n".join(sql))


if __name__ == "__main__":
    main()
