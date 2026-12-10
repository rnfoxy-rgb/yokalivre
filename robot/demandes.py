#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Yokalivré — traitement automatique des boutiques qui s'inscrivent.

Toutes les heures, le robot lit les propositions « boutique » en attente
(formulaire « Proposer un site ») et, pour chacune :

  1. ne garde des mots-clés que ceux que le moteur connaît (lexique.js) :
     « pas cher », « promo », « meilleur prix »… ne servent à rien et sont jetés ;
  2. en déduit les univers de la boutique (Modélisme, Mode & Vêtements…) ;
  3. lit le site et la page de livraison donnée par la boutique, avec les
     mêmes règles que le robot d'inspection (robots.txt, 2 s entre deux pages) ;
  4. PUBLIE seul quand tout est prouvé ; sinon met « à vérifier » avec la
     raison, et un humain tranche.

Un territoire n'est « confirmé » que si la page de la boutique le dit.
Un territoire coché par la boutique mais absent de sa page reste « déclaré ».

Variables d'environnement : SUPABASE_SERVICE_KEY (clé secrète, jamais dans le code).
"""

import json
import os
import re
import sys
import urllib.parse
from datetime import date, datetime, timezone

import requests
from bs4 import BeautifulSoup

from inspecte import Site, inspecte, lit_livraison, plat

SUPABASE = "https://mhjwzcftxcbkgoclxvtp.supabase.co"
ICI = os.path.dirname(os.path.abspath(__file__))
LEXIQUE = os.path.join(ICI, "..", "lexique.js")

MAX_PUBLICATIONS_PAR_PASSAGE = 5   # au-delà : « à vérifier », contre une vague de faux sites
MAX_MOTS = 30
MAX_UNIVERS = 3

# Territoires : id en base -> nom affiché dans le formulaire
TERRITOIRES = {
    0: "Martinique", 1: "Guadeloupe", 2: "Guyane", 3: "La Réunion", 4: "Mayotte",
    5: "Saint-Martin", 6: "Saint-Barthélemy", 7: "Saint-Pierre-et-Miquelon",
    8: "Polynésie française", 9: "Nouvelle-Calédonie", 10: "Wallis-et-Futuna",
}
DROM = {0, 1, 2, 3, 4}   # couverts par une mention générale « DOM » / « outre-mer »

# Contenus qu'on ne publie jamais sans un humain.
# (Pas « escort » : la Ford Escort est partout en auto et en modélisme.)
INTERDITS = [r"\bcasinos?\b", r"paris sportifs", r"\bbetting\b", r"\bporno?\b",
             r"\bviagra\b", r"\bcialis\b", r"crypto[- ]?monnaies?"]


# --------------------------------------------------------------------------
# Lexique : le même que celui du moteur du site
# --------------------------------------------------------------------------

def charge_lexique():
    js = open(LEXIQUE, encoding="utf-8").read()
    lex = {}
    for nom, tableau in re.findall(r"\['([^']+)',new Set\((\[[^\]]*\])\)\]", js):
        lex[nom] = set(json.loads(tableau))
    if len(lex) < 10:
        raise SystemExit("lexique.js illisible : univers introuvables")
    return lex


def propre(s):
    """Même nettoyage que la fonction propre() du site."""
    t = plat(s or "")
    t = re.sub(r"[-’']", " ", t)
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def expressions(t):
    """Mêmes expressions que lexique.js : « radio commandé » = rc."""
    t = re.sub(r"\bradio ?command(e|es|ee|ees)\b", "rc", t)
    t = re.sub(r"\b(voitures?|camions?|bateaux?|avions?|helicopteres?|tanks?|robots?|jouets?|"
               r"engins?|quads?|motos?|trucks?|buggys?) tele ?command(e|es|ee|ees)\b", r"\1 rc", t)
    t = re.sub(r"\btele ?command(ee|ees)\b", "rc", t)
    return t


def variantes(m):
    return {m, re.sub(r"s$", "", m), re.sub(r"x$", "", m)}


def classe_mots(texte, lex):
    """Rend (mots gardés, mots jetés, univers triés par poids)."""
    gardes, jetes, poids = [], [], {}
    for m in expressions(propre(texte)).split(" "):
        if not m or (len(m) <= 2 and m not in ("rc", "tv", "pc")):
            continue
        touches = [u for u, s in lex.items() if variantes(m) & s]
        if touches:
            if m not in gardes:
                gardes.append(m)
                # Un mot propre à un seul univers (« traxxas ») pèse 1 ;
                # un mot partagé (« pièces », « moteur », « câble ») se divise.
                for u in touches:
                    poids[u] = poids.get(u, 0) + 1 / len(touches)
        elif m not in jetes:
            jetes.append(m)
    univers = sorted(poids.items(), key=lambda x: -x[1])
    return gardes[:MAX_MOTS], jetes, univers


# Même règle que EXCLUSIF dans lexique.js : une boutique de modélisme
# n'a rien à faire dans « Pièces » ou « Auto ».
EXCLUSIF = {"Modélisme": ["Modélisme", "Jouets & Enfants"]}


def choisit_univers(univers):
    """Garde les univers vraiment portés par les mots, pas les touches isolées."""
    if not univers:
        return []
    haut = univers[0][1]
    retenus = [u for u, n in univers if n >= 1.5 and n >= haut * 0.5]
    if not retenus:
        # Trop peu de mots pour trancher : on ne garde un univers que s'il est seul en tête.
        ex = [u for u, n in univers if n == haut]
        retenus = ex if len(ex) == 1 else []
    for u, permis in EXCLUSIF.items():
        if u in retenus:
            retenus = [x for x in retenus if x in permis]
    return retenus


def disperse(gardes, univers):
    """Bourrage : des mots qui partent dans tous les sens (iphone, robe, pneu, lego…)."""
    if len(gardes) < 4 or not univers:
        return False
    forts = [u for u, n in univers if n >= 1]
    total = sum(n for _, n in univers)
    return len(forts) >= 5 and univers[0][1] < total * 0.35


# --------------------------------------------------------------------------
# Base
# --------------------------------------------------------------------------

class Base:
    def __init__(self, cle):
        # Les nouvelles clés secrètes (sb_secret_…) passent par l'en-tête apikey
        # seul ; seules les anciennes clés JWT vont aussi dans Authorization.
        self.h = {"apikey": cle, "Content-Type": "application/json"}
        if not cle.startswith("sb_"):
            self.h["Authorization"] = "Bearer " + cle

    def get(self, table, **params):
        r = requests.get(f"{SUPABASE}/rest/v1/{table}", params=params, headers=self.h, timeout=25)
        if r.status_code >= 400:
            raise RuntimeError(f"{table}: {r.status_code} {r.text[:300]}")
        return r.json()

    def post(self, table, donnees, rendre=True):
        h = dict(self.h, Prefer="return=representation" if rendre else "return=minimal")
        r = requests.post(f"{SUPABASE}/rest/v1/{table}", headers=h, json=donnees, timeout=25)
        if r.status_code >= 400:
            raise RuntimeError(f"{table}: {r.status_code} {r.text[:300]}")
        return r.json() if rendre else None

    def patch(self, table, filtre, donnees):
        r = requests.patch(f"{SUPABASE}/rest/v1/{table}", params=filtre,
                           headers=dict(self.h, Prefer="return=minimal"), json=donnees, timeout=25)
        if r.status_code >= 400:
            raise RuntimeError(f"{table}: {r.status_code} {r.text[:300]}")


def hote(u):
    try:
        return urllib.parse.urlparse(u).netloc.lower().removeprefix("www.")
    except Exception:
        return ""


def territoires_coches(texte):
    """Le formulaire envoie « Martinique, Guadeloupe, … » : on les ramène aux ids."""
    t = plat(texte or "")
    return {tid for tid, nom in TERRITOIRES.items() if plat(nom) in t}


# --------------------------------------------------------------------------
# Traitement d'une proposition
# --------------------------------------------------------------------------

def examine(p, lex, hotes_connus, noms_connus):
    """Rend (verdict, raisons, fiche boutique, livraisons). verdict = publiee | a_verifier."""
    raisons = []
    url = (p.get("url") or "").strip()
    source = (p.get("source") or "").strip()
    nom = re.sub(r"\s+", " ", (p.get("nom") or "").strip())[:80]

    if not url.startswith("https://"):
        return "a_verifier", ["adresse du site absente ou non sécurisée (https)"], None, None
    if hote(url) in hotes_connus:
        return "a_verifier", ["ce site est déjà dans l'annuaire"], None, None
    if nom.lower() in noms_connus:
        return "a_verifier", ["une boutique porte déjà ce nom"], None, None

    # 1. Mots-clés -> univers
    gardes, jetes, univers = classe_mots(p.get("mots") or "", lex)
    cats = choisit_univers(univers)
    if not gardes:
        raisons.append("aucun mot-clé reconnu par le moteur (à ajouter au lexique ?)")
    elif not cats:
        raisons.append("pas assez de mots-clés pour choisir un univers")
    if disperse(gardes, univers):
        raisons.append("mots-clés dans tous les univers à la fois : bourrage possible")
    elif len(cats) > MAX_UNIVERS:
        raisons.append(f"mots-clés trop dispersés ({len(cats)} univers) : bourrage possible")

    # 2. Le site
    rapport = inspecte(url)
    if any(i.startswith("accueil injoignable") for i in rapport["incidents"]):
        return "a_verifier", raisons + ["le site ne répond pas"], None, None
    site = Site(url)
    _, accueil = site.get(site.base + "/")
    texte_accueil = plat(BeautifulSoup(accueil or "", "html.parser").get_text(" "))
    alertes = sorted({m.group(0) for x in INTERDITS for m in [re.search(x, texte_accueil)] if m})
    if alertes:
        raisons.append("contenu sensible repéré sur l'accueil : " + ", ".join(alertes))

    # Les mots déclarés doivent se retrouver sur le site, sinon c'est du vent.
    vocab = set(rapport.get("mots_cles") or []) | set(texte_accueil.split())
    if gardes and len(texte_accueil) > 800 and not any(variantes(m) & vocab for m in gardes):
        raisons.append("aucun des mots-clés n'apparaît sur le site")

    # 3. La page de livraison donnée par la boutique (prioritaire), sinon celles trouvées
    constats = list(rapport["constats"])
    if source:
        if hote(source) != hote(url):
            raisons.append("la page de livraison n'est pas sur le site de la boutique")
            source = ""
        else:
            e, h = site.get(source)
            if e == "ok" and h:
                constats = lit_livraison(BeautifulSoup(h, "html.parser").get_text(" "), source) + constats
            else:
                raisons.append(f"page de livraison illisible ({e})")
                source = ""
    if not source:
        lues = [c["source"] for c in constats
                if c["statut"] != "exclu" and (c["territoires"] or c["global"])]
        source = lues[0] if lues else ""

    exclusions = [c for c in constats if c["statut"] == "exclu"]
    positifs = [c for c in constats if c["statut"] != "exclu" and (c["territoires"] or c["global"])]
    if exclusions:
        raisons.append("le site contient une exclusion : « " + exclusions[0]["phrase"][:140] + " »")

    vus = set()
    mention_vague = False
    for c in positifs:
        vus |= set(c["territoires"])
        if c["global"]:
            mention_vague = True    # « DOM-TOM », « outre-mer » : jamais une confirmation à elle seule
    coches = territoires_coches(p.get("territoires"))
    confirmes = (coches & vus) if coches else vus
    declares = coches - vus
    if not confirmes:
        if mention_vague:
            raisons.append("mention générale « DOM-TOM » / « outre-mer » sans territoire confirmé : à vérifier")
        else:
            raisons.append("aucun territoire confirmé par une page du site")
    if not source:
        raisons.append("aucune page source de livraison")

    fiche = {
        "nom": nom or (rapport.get("nom") or hote(url))[:80],
        "url": rapport.get("base") or url,
        "pays": (p.get("pays") or "France").strip()[:60],
        "type": "spécialisée" if len(cats) <= 2 else "grande enseigne",
        "categories": cats,
        "mots_cles": " ".join(gardes),
        "source": source or None,
        "verifie_le": date.today().isoformat(),
        "recherche_url": None,
        "hors_tva": bool(rapport.get("hors_tva")),
        "exclu": False,
        "sur_place": False,
    }
    ru = rapport.get("recherche_url")
    if ru:
        ru = ru.replace("{q}", "") if ru.endswith("{q}") else (ru if ru.endswith("=") else None)
        if ru and ru.startswith("https://") and hote(ru) == hote(url):
            fiche["recherche_url"] = ru

    livraisons = [(t, "confirme") for t in sorted(confirmes)] + [(t, "declare") for t in sorted(declares)]
    trace = {"mots_gardes": gardes, "mots_jetes": jetes, "univers": univers,
             "confirmes": sorted(confirmes), "declares": sorted(declares), "source": source}
    return ("a_verifier" if raisons else "publiee"), raisons, fiche, (livraisons, trace)


def main():
    cle = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
    if not cle:
        print("SUPABASE_SERVICE_KEY absente : rien à faire (à ajouter dans les secrets GitHub).")
        return
    base = Base(cle)
    lex = charge_lexique()

    attente = base.get("propositions", select="*", nature="eq.boutique",
                       statut="eq.en_attente", order="cree_le", limit="30")
    if not attente:
        print("Aucune inscription en attente.")
        return
    connues = base.get("boutiques", select="nom,url")
    hotes_connus = {hote(b["url"]) for b in connues}
    noms_connus = {b["nom"].lower() for b in connues}

    publiees = 0
    for p in attente:
        print(f"— {p.get('nom')} ({p.get('url')})", flush=True)
        try:
            verdict, raisons, fiche, suite = examine(p, lex, hotes_connus, noms_connus)
        except Exception as e:
            verdict, raisons, fiche, suite = "a_verifier", [f"plantage du robot : {type(e).__name__}: {e}"], None, None
        if verdict == "publiee" and publiees >= MAX_PUBLICATIONS_PAR_PASSAGE:
            verdict, raisons = "a_verifier", ["trop d'inscriptions d'un coup : file d'attente humaine"]

        maj = {"statut": verdict, "traite": True,
               "traite_le": datetime.now(timezone.utc).isoformat(),
               "rapport": {"raisons": raisons, **(suite[1] if suite else {}),
                           "fiche": fiche}}
        if verdict == "publiee":
            ligne = base.post("boutiques", fiche)[0]
            livraisons, _ = suite
            base.post("livraisons", [{"boutique_id": ligne["id"], "territoire_id": t, "statut": s}
                                     for t, s in livraisons], rendre=False)
            maj["boutique_id"] = ligne["id"]
            hotes_connus.add(hote(fiche["url"]))
            noms_connus.add(fiche["nom"].lower())
            publiees += 1
            print(f"   PUBLIÉE : {', '.join(fiche['categories'])} — territoires confirmés "
                  f"{suite[1]['confirmes']}", flush=True)
        else:
            print("   À VÉRIFIER : " + " ; ".join(raisons), flush=True)
        base.patch("propositions", {"id": f"eq.{p['id']}"}, maj)

    print(f"\n{len(attente)} inscription(s) traitée(s), {publiees} publiée(s) automatiquement.")


def essai(url, source, mots, territoires):
    """Essai à blanc, sans base : python3 demandes.py --essai URL SOURCE "mots" "Martinique, …" """
    lex = charge_lexique()
    p = {"nom": "", "url": url, "source": source, "mots": mots, "territoires": territoires}
    verdict, raisons, fiche, suite = examine(p, lex, set(), set())
    print(json.dumps({"verdict": verdict, "raisons": raisons, "fiche": fiche,
                      "trace": suite[1] if suite else None}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if len(sys.argv) == 6 and sys.argv[1] == "--essai":
        essai(*sys.argv[2:])
    else:
        main()
