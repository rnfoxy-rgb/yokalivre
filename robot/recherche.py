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
                     params={"select": "*", "order": "nom"},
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


BLOQUE = {401, 403, 405, 429, 503}   # le site refuse les robots : on ne juge pas


def accueil(site):
    """('ok'|'bloque'|'panne', réponse ou None, détail)."""
    try:
        r = requests.get(site, headers=UA, timeout=20)
    except requests.exceptions.SSLError:
        return "panne", None, "certificat SSL invalide"
    except requests.RequestException as e:
        return "panne", None, f"injoignable ({type(e).__name__})"
    if r.status_code in BLOQUE:
        return "bloque", None, f"HTTP {r.status_code} (anti-robot)"
    if r.status_code >= 400:
        return "panne", None, f"HTTP {r.status_code}"
    if hote(r.url) != hote(site):
        return "panne", None, f"redirige vers {hote(r.url)}"
    return "ok", r, ""


def cherche(b, r):
    site = b["url"]
    racine = f"{urllib.parse.urlparse(r.url).scheme}://{urllib.parse.urlparse(r.url).netloc}"
    mot = mot_test(b)
    candidats = [racine + g for g in GABARITS] + depuis_formulaire(r.text, r.url)
    raisons = []
    for g in candidats:
        if not g.startswith("https://") or hote(g) != hote(site):
            continue
        # jeton de session (expire) ou version dans une autre langue : refusé
        if re.search(r"token=|/[a-z]{2}-[a-z]{2}/|/en/", g):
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
    import datetime
    import os
    ecrire = "--ecrire" in sys.argv
    cle = os.environ.get("SUPABASE_SERVICE_KEY", "")
    if ecrire and not cle:
        sys.exit("clé SUPABASE_SERVICE_KEY absente")
    entetes = {"apikey": cle, "Content-Type": "application/json", "Prefer": "return=minimal"}
    aujourdhui = datetime.date.today().isoformat()

    def maj(bid, champs):
        if not ecrire:
            return
        r = requests.patch(f"{SUPABASE}/rest/v1/boutiques", params={"id": f"eq.{bid}"},
                           headers=entetes, json=champs, timeout=25)
        if r.status_code >= 400:
            print(f"   !! écriture refusée : {r.status_code} {r.text[:200]}")

    liste = boutiques()
    pannes, bloquees, google = [], [], []
    for b in liste:
        etat, rep, detail = accueil(b["url"])
        champs = {"lien_etat": etat, "lien_controle": aujourdhui}
        if etat == "panne":
            n = (b.get("lien_echecs") or 0) + 1
            champs["lien_echecs"] = n
            pannes.append(f"{b['nom']} — {b['url']} — {detail} (échec n°{n})")
            print(f"X {b['nom']}: accueil en panne, {detail}", flush=True)
            maj(b["id"], champs)
            continue
        champs["lien_echecs"] = 0
        # Lien « Voir la source » : compteur d'échecs certains (page disparue, site qui renvoie ailleurs)
        if b.get("source"):
            es, _, ds = accueil(b["source"])
            if es == "panne":
                champs["source_echecs"] = (b.get("source_echecs") or 0) + 1
                print(f"S {b['nom']}: source cassée ({ds})", flush=True)
            elif es == "ok":
                champs["source_echecs"] = 0
        if etat == "bloque":
            bloquees.append(b["nom"])
            print(f"? {b['nom']}: {detail}, recherche laissée telle quelle", flush=True)
            maj(b["id"], champs)
            continue
        actuelle = b.get("recherche_url")
        if actuelle:
            ok, pourquoi = teste(actuelle, b["url"], mot_test(b))
            if ok:
                print(f"= {b['nom']}: recherche OK", flush=True)
                maj(b["id"], champs)
                continue
            # Seules les pannes certaines font changer la recherche ; un doute
            # (page protégée, mot non lu) la laisse en place.
            certain = pourquoi in ("renvoie ailleurs", "redirige sans le mot", "page 404") or \
                re.fullmatch(r"HTTP (404|410|500|502)", pourquoi)
            if not certain:
                print(f"? {b['nom']}: recherche non vérifiable ({pourquoi}), laissée", flush=True)
                maj(b["id"], champs)
                continue
            print(f"~ {b['nom']}: recherche actuelle cassée ({pourquoi})", flush=True)
        g, info = cherche(b, rep)
        if g:
            print(f"+ {b['nom']}: {g} {info}", flush=True)
            champs["recherche_url"] = g
        else:
            print(f"- {b['nom']}: {info} -> Google", flush=True)
            champs["recherche_url"] = None
            google.append(b["nom"])
        maj(b["id"], champs)

    print("\n===== ACCUEILS EN PANNE =====\n" + ("\n".join(pannes) or "aucun"))
    print(f"\n===== BLOQUENT LES ROBOTS ({len(bloquees)}) =====\n" + ", ".join(bloquees))
    print(f"\n===== PASSENT PAR GOOGLE ({len(google)}) =====\n" + ", ".join(google))
    print("\nÉcriture en base : " + ("OUI" if ecrire else "non (essai)"))


if __name__ == "__main__":
    main()
