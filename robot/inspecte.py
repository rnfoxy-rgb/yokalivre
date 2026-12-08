#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Yokalivré — robot d'inspection de boutiques.

Pour chaque URL de boutique donnée, il lit le site et rapporte ce qu'il a VU,
avec la page source et la date. Il ne conclut jamais "livre l'outre-mer" tout
seul : il classe en confirme / exclu / a_verifier et joint la phrase trouvée.

Usage :
    python3 inspecte.py candidats.txt > resultats.json
"""

import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.robotparser
from datetime import date

import requests
from bs4 import BeautifulSoup

UA = "YokalivreBot/0.1 (+https://yokalivre.pages.dev ; annuaire de livraison outre-mer)"
PAUSE = 2.0          # secondes entre deux requêtes sur un même domaine
TIMEOUT = 25
MAX_PAGES_LIVRAISON = 6
MAX_PRODUITS = 250

# --------------------------------------------------------------------------
# Territoires
# --------------------------------------------------------------------------

# 986 et 987 sont aussi des Porsche Boxster et Cayman : un code a trois
# chiffres ne compte que dans une phrase qui parle d'envoi.
CONTEXTE_LIVRAISON = [
    r"livr", r"exp[eé]di", r"envoi", r"\bport\b", r"colis", r"transport",
    r"d[eé]lai", r"zone", r"destination", r"frais", r"outre[\s\-]?mer", r"\bdom\b",
]

# Pour chaque territoire : son nom, les motifs de NOM (toujours valables)
# et les CODES postaux (valables seulement dans une phrase qui parle d'envoi).
TERRITOIRES = {
    0:  ("Martinique",              [r"martinique"],                      ["972"]),
    1:  ("Guadeloupe",              [r"guadeloupe"],                      ["971"]),
    2:  ("Guyane",                  [r"guyane"],                          ["973"]),
    3:  ("La Réunion",              [r"\br[eé]union\b"],                  ["974"]),
    4:  ("Mayotte",                 [r"mayotte"],                         ["976"]),
    5:  ("Saint-Martin",            [r"saint[- ]martin"],                 ["978"]),
    6:  ("Saint-Barthélemy",        [r"saint[- ]barth"],                  ["977"]),
    7:  ("Saint-Pierre-et-Miquelon",[r"saint[- ]pierre[- ]et[- ]miquelon"],["975"]),
    8:  ("Polynésie française",     [r"polyn[eé]sie", r"tahiti"],         ["987"]),
    9:  ("Nouvelle-Calédonie",      [r"nouvelle[- ]cal[eé]donie", r"\bcal[eé]donie\b"], ["988"]),
    10: ("Wallis-et-Futuna",        [r"wallis", r"futuna"],               ["986"]),
}

# Mentions globales : couvrent plusieurs territoires d'un coup.
# Attention aux bornes de mot : sans elles, "dom" se retrouve dans
# "domaines", "domicile", "dommage", et tout devient un faux positif.
# "com" (collectivite d'outre-mer) est volontairement absent : trop
# present dans les adresses et les mots courants pour valoir quoi que ce soit.
GLOBAL_POSITIF = [
    r"\bdom[\s\-]?tom\b", r"\bd\.o\.m\.?", r"\bdom\b[\s\-]?/?[\s\-]?\btom\b",
    r"outre[\s\-]?mer", r"\bdrom\b",
    r"d[eé]partements? d.outre[\s\-]?mer", r"territoires? d.outre[\s\-]?mer",
    r"\bantilles\b",
]

# Formules qui EXCLUENT l'outre-mer. Priorité absolue sur le positif.
EXCLUSIONS = [
    r"hors dom[\s\-]?tom", r"hors d\.?o\.?m", r"hors outre[\s\-]?mer",
    r"hors corse et dom", r"hors corse, dom", r"dom[\s\-]?tom exclus",
    r"outre[\s\-]?mer exclus?", r"sauf dom[\s\-]?tom", r"sauf outre[\s\-]?mer",
    r"(?:uniquement|seulement) (?:en |vers )?(?:france )?m[eé]tropol",
    r"france m[eé]tropolitaine (?:uniquement|seulement)",
    r"m[eé]tropole (?:uniquement|seulement)",
    r"ne livrons (?:\w+ )?pas (?:encore )?(?:en |les |vers |dans (?:les )?)?(?:dom|outre)",
    r"pas de livraison (?:en |vers |dans les )?(?:dom|outre)",
    r"ne livrons pas (?:en |vers )?(?:dom|outre|hors)",
    r"livraison (?:en |uniquement en )?france m[eé]tropolitaine et corse",
    # Les refus polis, relevés sur de vraies pages :
    # « Nous ne proposons pas (encore) les livraisons dans les DOM-TOM »
    # « Nous ne pouvons pas livrer les DOM-TOM directement »
    r"ne proposons pas (?:encore )?(?:de |les |la )?livraisons?.{0,40}(?:dom|outre|localisation|etranger)",
    r"ne pouvons pas livrer (?:en |les |vers )?(?:dom|outre)",
    r"ne (?:livre|dessert) pas (?:encore )?(?:en |les |vers )?(?:dom|outre)",
    r"(?:a l'exclusion|à l'exclusion) des? dr?om",
]

# Facturation hors TVA pour l'outre-mer : 20 % d'ecart avant tout le reste
DETAXE = [
    r"hors tva", r"\bht\b", r"d[eé]taxe", r"exon[eé]r[eé]\w* de (?:la )?tva",
    r"prix (?:factur[eé]s? )?hors taxes?", r"sans tva",
]

# Pages où chercher les conditions de livraison
MOTS_PAGE_LIVRAISON = [
    "livraison", "expedition", "expédition", "frais-de-port", "frais de port",
    "shipping", "transport", "cgv", "conditions-generales", "conditions générales",
    "vente", "faq", "aide", "delais", "délais", "zones",
]

MOTS_AFFILIATION = [
    "affiliation", "affilie", "affilié", "affiliate", "programme-partenaire",
    "devenir-partenaire", "partner-program", "parrainage-pro",
]

# --------------------------------------------------------------------------
# Plateformes
# --------------------------------------------------------------------------

PLATEFORMES = [
    # (nom, signatures dans le HTML, gabarit d'URL de recherche, flux catalogue)
    ("Shopify",
     [r"cdn\.shopify\.com", r"Shopify\.theme", r"shopify-features"],
     "{base}/search?q=",
     "{base}/products.json?limit=250"),
    ("PrestaShop",
     [r"prestashop", r"/modules/ps_", r"var prestashop"],
     "{base}/recherche?controller=search&s=",
     None),
    ("WooCommerce",
     [r"woocommerce", r"wp-content/plugins/woocommerce"],
     "{base}/?s={q}&post_type=product",
     "{base}/wp-json/wc/store/v1/products?per_page=100"),
    ("WordPress",
     [r"wp-content", r"wp-includes"],
     "{base}/?s=",
     None),
    ("Magento",
     [r"Magento", r"/static/version", r"mage/cookies"],
     "{base}/catalogsearch/result/?q=",
     None),
    ("BigCommerce",
     [r"bigcommerce"],
     "{base}/search.php?search_query=",
     None),
    ("Wix",
     [r"wix\.com", r"wixstatic"],
     None, None),
]

STOP = set("""le la les un une des du de et ou a au aux en pour par sur avec sans dans ce cet cette
ces son sa ses leur leurs est sont etre avoir plus moins tres tout tous toute toutes autre autres
nos notre votre vos mon ma mes se qui que quoi dont ou si ne pas non oui il elle ils elles on nous
vous je tu me te lui leurs comme chez vers apres avant entre pendant depuis jusqu lors meme aussi
bien mal grand petit nouveau nouvelle neuf occasion prix euro euros ttc ht livraison stock
produit produits article articles ref reference modele type taille couleur noir blanc rouge bleu
vert gris jaune lot pack kit set paire piece pieces mm cm kg
the and for with from this that your our you""".split())


# --------------------------------------------------------------------------
# Outils
# --------------------------------------------------------------------------

# Reconnait un motif qui n'est qu'un code a trois chiffres, du genre r"\b972\b"


def sans_accents(t):
    t = unicodedata.normalize("NFD", t)
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def plat(t):
    """Texte aplati : minuscules, sans accents, espaces normalisés."""
    return re.sub(r"\s+", " ", sans_accents(t or "").lower())


def base_de(url):
    p = urllib.parse.urlparse(url)
    return f"{p.scheme}://{p.netloc}"


class Site:
    """Un site, avec son robots.txt, son cache de pages et son rythme."""

    def __init__(self, url):
        self.base = base_de(url)
        self.hote = urllib.parse.urlparse(self.base).netloc
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "fr-FR,fr;q=0.9",
        })
        self.cache = {}
        self.dernier = 0.0
        self.rp = urllib.robotparser.RobotFileParser()
        try:
            self.rp.set_url(self.base + "/robots.txt")
            self.rp.read()
            self.robots_lu = True
        except Exception:
            self.robots_lu = False

    def autorise(self, url):
        if not self.robots_lu:
            return True
        try:
            return self.rp.can_fetch(UA, url)
        except Exception:
            return True

    def get(self, url, json_attendu=False):
        if url in self.cache:
            return self.cache[url]
        if not self.autorise(url):
            self.cache[url] = ("robots", None)
            return self.cache[url]
        attente = PAUSE - (time.time() - self.dernier)
        if attente > 0:
            time.sleep(attente)
        try:
            r = self.s.get(url, timeout=TIMEOUT, allow_redirects=True)
            self.dernier = time.time()
            if r.status_code >= 400:
                res = (f"http{r.status_code}", None)
            elif json_attendu:
                res = ("ok", r.json())
            else:
                # Sans en-tete de jeu de caracteres, requests suppose du
                # latin-1 et les accents francais ressortent en "Ã©".
                if not r.encoding or "charset" not in r.headers.get("content-type", ""):
                    r.encoding = r.apparent_encoding or r.encoding
                res = ("ok", r.text)
        except Exception as e:
            self.dernier = time.time()
            res = (type(e).__name__, None)
        self.cache[url] = res
        return res


# --------------------------------------------------------------------------
# Analyse
# --------------------------------------------------------------------------

def phrases(texte):
    return [p.strip() for p in re.split(r"(?<=[.!?;])\s+|\n", texte) if p.strip()]


def lit_livraison(texte, source):
    """Cherche les mentions de territoires et les classe. Rend une liste de constats."""
    constats = []
    for ph in phrases(texte):
        if len(ph) > 400:
            continue
        p = plat(ph)
        exclu = any(re.search(x, p) for x in EXCLUSIONS)

        contexte = any(re.search(c, p) for c in CONTEXTE_LIVRAISON)

        touches = set()
        for tid, (nom, motifs, codes) in TERRITOIRES.items():
            if any(re.search(m, p) for m in motifs):
                touches.add(tid)
            elif contexte and any(re.search(r"\b" + c + r"\b", p) for c in codes):
                touches.add(tid)
        global_touche = any(re.search(g, p) for g in GLOBAL_POSITIF)

        # Une formule d'exclusion compte meme sans territoire nomme :
        # "France metropolitaine uniquement" dit tout.
        if not touches and not global_touche and not exclu:
            continue

        constats.append({
            "territoires": sorted(touches),
            "global": global_touche,
            "hors_tva": any(re.search(d, p) for d in DETAXE),
            "statut": "exclu" if exclu else "a_verifier",
            "phrase": re.sub(r"\s+", " ", ph)[:300],
            "source": source,
        })
    return constats


def detecte_plateforme(html, base):
    for nom, sig, rech, flux in PLATEFORMES:
        if any(re.search(s, html, re.I) for s in sig):
            return {
                "plateforme": nom,
                "recherche_url": rech.format(base=base, q="{q}") if rech else None,
                "flux": flux.format(base=base) if flux else None,
            }
    return {"plateforme": None, "recherche_url": None, "flux": None}


def url_recherche_formulaire(soup, base):
    """Dernier recours : lire l'action du formulaire de recherche de la page."""
    for f in soup.find_all("form"):
        champs = " ".join(
            (i.get("name") or "") + " " + (i.get("type") or "") + " " + (i.get("placeholder") or "")
            for i in f.find_all(["input", "button"])
        ).lower()
        action = f.get("action") or ""
        if "search" in (action + champs) or "recherche" in (action + champs) or "q" in champs.split():
            nom = None
            for i in f.find_all("input"):
                if (i.get("type") or "text") in ("text", "search") and i.get("name"):
                    nom = i["name"]
                    break
            if not nom:
                continue
            cible = urllib.parse.urljoin(base + "/", action or "/")
            sep = "&" if "?" in cible else "?"
            return f"{cible}{sep}{nom}="
    return None


def liens_utiles(soup, base, mots):
    trouves = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        libelle = plat(a.get_text(" "))
        cible = plat(href)
        if any(m in cible or m in libelle for m in (plat(x) for x in mots)):
            u = urllib.parse.urljoin(base + "/", href)
            if urllib.parse.urlparse(u).netloc == urllib.parse.urlparse(base).netloc:
                u = u.split("#")[0]
                if u not in trouves:
                    trouves.append(u)
    return trouves


def vocabulaire(titres):
    freq = {}
    for t in titres:
        for mot in re.findall(r"[a-zA-Zàâäéèêëîïôöùûüç0-9\-]{3,}", plat(t)):
            if mot in STOP or mot.isdigit():
                continue
            freq[mot] = freq.get(mot, 0) + 1
    ordre = sorted(freq.items(), key=lambda x: (-x[1], x[0]))
    return [m for m, _ in ordre[:80]]


def catalogue(site, infos):
    """Rend (titres, marques devinées). Lit le flux de la plateforme si possible."""
    titres = []
    flux = infos.get("flux")
    if flux:
        etat, data = site.get(flux, json_attendu=True)
        if etat == "ok" and data:
            if isinstance(data, dict) and "products" in data:
                for p in data["products"][:MAX_PRODUITS]:
                    if p.get("title"):
                        titres.append(p["title"])
                        if p.get("vendor"):
                            titres.append(p["vendor"])
            elif isinstance(data, list):
                for p in data[:MAX_PRODUITS]:
                    if isinstance(p, dict) and p.get("name"):
                        titres.append(p["name"])
    if not titres:
        # Repli : plan du site produits
        for chemin in ("/sitemap_products_1.xml", "/sitemap.xml", "/sitemap_index.xml"):
            etat, xml = site.get(site.base + chemin)
            if etat == "ok" and xml and "<loc" in xml:
                locs = re.findall(r"<loc>([^<]+)</loc>", xml)[:MAX_PRODUITS]
                for u in locs:
                    bout = urllib.parse.urlparse(u).path.rstrip("/").split("/")[-1]
                    if bout and not bout.endswith(".xml"):
                        titres.append(bout.replace("-", " "))
                if titres:
                    break
    return titres


def courriel(textes):
    for t in textes:
        for m in re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", t or ""):
            if not re.search(r"\.(png|jpg|jpeg|gif|webp|svg|css|js)$", m, re.I):
                if not m.lower().startswith(("no-reply", "noreply", "wordpress@", "example@")):
                    return m
    return None


# --------------------------------------------------------------------------
# Inspection d'une boutique
# --------------------------------------------------------------------------

def inspecte(url, local=False):
    r = {
        "url": url,
        "lu_le": date.today().isoformat(),
        "nom": None,
        "plateforme": None,
        "recherche_url": None,
        "constats": [],
        "statut_global": "inconnu",
        "hors_tva": False,
        "local": False,
        "mots_cles": [],
        "nb_produits_lus": 0,
        "courriel": None,
        "affiliation": None,
        "pages_lues": [],
        "incidents": [],
    }

    r["local"] = local

    site = Site(url)
    r["base"] = site.base
    etat, html = site.get(site.base + "/")
    if etat != "ok" or not html:
        r["incidents"].append(f"accueil injoignable ({etat})")
        return r

    soup = BeautifulSoup(html, "html.parser")
    if soup.title and soup.title.string:
        r["nom"] = re.sub(r"\s+", " ", soup.title.string).strip()[:120]

    infos = detecte_plateforme(html, site.base)
    r["plateforme"] = infos["plateforme"]
    r["recherche_url"] = infos["recherche_url"] or url_recherche_formulaire(soup, site.base)

    # Pages de livraison / CGV
    cibles = liens_utiles(soup, site.base, MOTS_PAGE_LIVRAISON)[:MAX_PAGES_LIVRAISON]
    textes = [soup.get_text(" ")]
    for u in cibles:
        e, h = site.get(u)
        if e != "ok" or not h:
            r["incidents"].append(f"{u} ({e})")
            continue
        t = BeautifulSoup(h, "html.parser").get_text(" ")
        textes.append(t)
        r["pages_lues"].append(u)
        r["constats"].extend(lit_livraison(t, u))

    # L'accueil aussi, au cas où la mention y figure (bandeau)
    r["constats"].extend(lit_livraison(textes[0], site.base + "/"))

    # Verdict proposé — jamais "confirmé" sans relecture humaine.
    # Cas réel : une page de livraison annonce l'outre-mer pendant que les
    # CGV gardent la clause type "hors DOM/TOM", périmée. Ce n'est pas un
    # refus, c'est une contradiction, et elle se tranche à la main.
    exclusions = [c for c in r["constats"] if c["statut"] == "exclu"]
    positifs = [c for c in r["constats"]
                if c["statut"] != "exclu" and (c["territoires"] or c["global"])]
    if exclusions and positifs:
        r["statut_global"] = "contradiction"
    elif exclusions:
        r["statut_global"] = "exclu"
    elif positifs:
        r["statut_global"] = "a_verifier"
    elif r["constats"]:
        r["statut_global"] = "a_verifier"
    else:
        r["statut_global"] = "aucune_mention"

    r["hors_tva"] = any(c.get("hors_tva") and c["statut"] != "exclu" for c in r["constats"])

    # Catalogue
    titres = catalogue(site, infos)
    r["nb_produits_lus"] = len(titres)
    r["mots_cles"] = vocabulaire(titres)

    # Contact et affiliation
    r["courriel"] = courriel(textes)
    aff = liens_utiles(soup, site.base, MOTS_AFFILIATION)
    r["affiliation"] = aff[0] if aff else None

    return r


def main():
    if len(sys.argv) < 2:
        print("usage: inspecte.py candidats.txt", file=sys.stderr)
        sys.exit(2)
    # Une liste dont la premiere ligne est "#local" decrit des boutiques
    # installees dans les territoires : on les garde, on les marque.
    urls = []
    local = False
    with open(sys.argv[1], encoding="utf-8") as f:
        for n, ligne in enumerate(f):
            ligne = ligne.strip()
            if n == 0 and ligne.lower() == "#local":
                local = True
            if ligne and not ligne.startswith("#"):
                urls.append(ligne.split("#")[0].strip())

    sortie = []
    for i, u in enumerate(urls, 1):
        print(f"[{i}/{len(urls)}]{' [local]' if local else ''} {u}", file=sys.stderr)
        try:
            sortie.append(inspecte(u, local=local))
        except Exception as e:
            sortie.append({"url": u, "incidents": [f"plantage: {type(e).__name__}: {e}"]})
    json.dump(sortie, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
