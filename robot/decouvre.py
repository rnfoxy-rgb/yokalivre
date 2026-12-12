#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Yokalivré — découverte de nouvelles boutiques (outil indépendant, lancé depuis l'administration).

Ce que le projet faisait déjà : vérifier des adresses qu'on lui donne (inspecte.py,
demandes.py). Il ne cherchait pas de boutiques sur le Web. Ce module ajoute :

  1. des requêtes de recherche (SerpApi) multilingues pour un territoire, avec une
     catégorie facultative — aucun filtre sur le pays d'origine de la boutique ;
  2. la vérification de chaque site trouvé, au niveau de la boutique et de la
     destination, en réutilisant Site / liens_utiles / lit_livraison d'inspecte.py ;
  3. le rapprochement avec les boutiques déjà enregistrées ;
  4. l'enregistrement dans la table « decouvertes » (jamais directement dans l'annuaire) :
     c'est l'administration qui valide l'ajout après lecture de la preuve.

Règles de statut par destination :
  confirme     — une phrase de la boutique (livraison, FAQ, CGV, tarifs) nomme CE
                 territoire avec un contexte d'envoi, et rien ne l'exclut ;
  a_verifier   — mention vague (« DOM-TOM », « livraison mondiale »), territoire vu
                 seulement dans un menu / liste de pays, ou preuve contradictoire ;
  exclu        — exclusion explicite (« nous ne livrons pas en Martinique ») ;
  aucune_preuve.
Une exclusion empêche toujours « confirme ».

Aucune clé n'est dans le code : SERPAPI_KEY et SUPABASE_SERVICE_KEY viennent des secrets.
Un problème (clé absente, quota épuisé, erreur de recherche) est écrit dans le lot, donc
visible dans l'administration ; il ne touche ni la recherche publique ni le formulaire.
"""

import json
import os
import re
import sys
import threading
import time
import urllib.parse
from datetime import date, datetime, timezone

import requests
from bs4 import BeautifulSoup

import inspecte
from inspecte import (EXCLUSIONS, GLOBAL_POSITIF, Site, liens_utiles, phrases,
                      plat, TERRITOIRES as TERR_FR)

SERPAPI = "https://serpapi.com/search.json"
MAX_REQUETES = 12          # par lot (le plan gratuit SerpApi : 100 recherches / mois)
MAX_CANDIDATS = 25         # sites vérifiés par lot
MAX_PAGES = 8

# --------------------------------------------------------------------------
# Vocabulaire : noms des territoires et termes de livraison, par langue
# --------------------------------------------------------------------------

LANGUES = ["fr", "en", "de", "es", "it", "nl", "pt", "ja"]

NOMS = {
    0: {"fr": ["Martinique"], "en": ["Martinique"], "de": ["Martinique"], "es": ["Martinica"],
        "it": ["Martinica"], "nl": ["Martinique"], "pt": ["Martinica"], "ja": ["マルティニーク"]},
    1: {"fr": ["Guadeloupe"], "en": ["Guadeloupe"], "de": ["Guadeloupe"], "es": ["Guadalupe"],
        "it": ["Guadalupa"], "nl": ["Guadeloupe"], "pt": ["Guadalupe"], "ja": ["グアドループ"]},
    2: {"fr": ["Guyane", "Guyane française"], "en": ["French Guiana"], "de": ["Französisch-Guayana"],
        "es": ["Guayana Francesa"], "it": ["Guyana francese"], "nl": ["Frans-Guyana"],
        "pt": ["Guiana Francesa"], "ja": ["フランス領ギアナ"]},
    3: {"fr": ["La Réunion"], "en": ["Reunion Island", "Réunion"], "de": ["Réunion"], "es": ["Reunión"],
        "it": ["Riunione"], "nl": ["Réunion"], "pt": ["Reunião"], "ja": ["レユニオン"]},
    4: {"fr": ["Mayotte"], "en": ["Mayotte"], "de": ["Mayotte"], "es": ["Mayotte"],
        "it": ["Mayotte"], "nl": ["Mayotte"], "pt": ["Mayotte"], "ja": ["マヨット"]},
    5: {"fr": ["Saint-Martin"], "en": ["Saint Martin", "St. Martin"], "de": ["Saint-Martin"],
        "es": ["San Martín"], "it": ["Saint-Martin"], "nl": ["Saint-Martin"],
        "pt": ["Saint-Martin"], "ja": ["サン・マルタン"]},
    6: {"fr": ["Saint-Barthélemy"], "en": ["Saint Barthélemy", "St. Barts"], "de": ["Saint-Barthélemy"],
        "es": ["San Bartolomé"], "it": ["San Bartolomeo"], "nl": ["Saint-Barthélemy"],
        "pt": ["São Bartolomeu"], "ja": ["サン・バルテルミー"]},
    7: {"fr": ["Saint-Pierre-et-Miquelon"], "en": ["Saint Pierre and Miquelon"],
        "de": ["Saint-Pierre und Miquelon"], "es": ["San Pedro y Miquelón"],
        "it": ["Saint-Pierre e Miquelon"], "nl": ["Saint-Pierre en Miquelon"],
        "pt": ["Saint-Pierre e Miquelon"], "ja": ["サンピエール島・ミクロン島"]},
    8: {"fr": ["Polynésie française", "Tahiti"], "en": ["French Polynesia"], "de": ["Französisch-Polynesien"],
        "es": ["Polinesia Francesa"], "it": ["Polinesia francese"], "nl": ["Frans-Polynesië"],
        "pt": ["Polinésia Francesa"], "ja": ["フランス領ポリネシア"]},
    9: {"fr": ["Nouvelle-Calédonie"], "en": ["New Caledonia"], "de": ["Neukaledonien"],
        "es": ["Nueva Caledonia"], "it": ["Nuova Caledonia"], "nl": ["Nieuw-Caledonië"],
        "pt": ["Nova Caledónia"], "ja": ["ニューカレドニア"]},
    10: {"fr": ["Wallis-et-Futuna"], "en": ["Wallis and Futuna"], "de": ["Wallis und Futuna"],
         "es": ["Wallis y Futuna"], "it": ["Wallis e Futuna"], "nl": ["Wallis en Futuna"],
         "pt": ["Wallis e Futuna"], "ja": ["ウォリス・フツナ"]},
}

LIVRAISON = {
    "fr": ["livraison", "frais de port", "conditions de livraison"],
    "en": ["shipping policy", "shipping rates", "international shipping"],
    "de": ["Versandkosten", "Lieferung"],
    "es": ["gastos de envío", "envío"],
    "it": ["spedizione", "costi di spedizione"],
    "nl": ["verzendkosten", "verzending"],
    "pt": ["envio", "portes de envio"],
    "ja": ["送料", "配送"],
}

# Catégorie (nom d'univers du site) -> mot de recherche par langue. Repli : le nom français.
CATEGORIES = {
    "Pièces": {"fr": "pièces détachées", "en": "spare parts", "de": "Ersatzteile", "es": "repuestos"},
    "Auto": {"fr": "pièces auto", "en": "car parts", "de": "Autoteile", "es": "recambios coche"},
    "Moto": {"fr": "pièces moto", "en": "motorcycle parts", "de": "Motorradteile", "es": "piezas moto"},
    "Mode & Vêtements": {"fr": "vêtements", "en": "clothing", "de": "Kleidung", "es": "ropa"},
    "Jouets & Enfants": {"fr": "jouets", "en": "toys", "de": "Spielzeug", "es": "juguetes"},
    "Électronique": {"fr": "électronique", "en": "electronics", "de": "Elektronik", "es": "electrónica"},
    "Informatique": {"fr": "informatique", "en": "computer", "de": "Computer", "es": "informática"},
    "Téléphonie": {"fr": "téléphonie", "en": "mobile phones", "de": "Handys", "es": "móviles"},
    "Beauté": {"fr": "cosmétique", "en": "beauty", "de": "Kosmetik", "es": "cosmética"},
    "Sport": {"fr": "sport", "en": "sports", "de": "Sport", "es": "deporte"},
    "Loisirs": {"fr": "loisirs", "en": "hobby", "de": "Hobby", "es": "ocio"},
    "Modélisme": {"fr": "modélisme", "en": "RC models", "de": "Modellbau", "es": "modelismo"},
    "Outillage": {"fr": "outillage", "en": "power tools", "de": "Werkzeug", "es": "herramientas"},
}


def requetes(territoire_id, categorie, langues, maximum=MAX_REQUETES):
    """Générales d'abord, puis spécialisées si une catégorie est choisie. Sans doublon."""
    out = []

    def ajoute(q, langue):
        if q not in [x["q"] for x in out]:
            out.append({"q": q, "langue": langue, "type": "specialisee" if categorie else "generale"})

    generales = []
    for lg in langues:
        for nom in NOMS[territoire_id].get(lg, [])[:1]:
            for terme in LIVRAISON.get(lg, [])[:2]:
                generales.append((f'"{nom}" "{terme}"', lg))
    # une requête par langue d'abord (varier les langues), puis le reste
    vus = set()
    premieres = [g for g in generales if not (g[1] in vus or vus.add(g[1]))]
    for q, lg in premieres + generales:
        if q not in [x["q"] for x in out]:
            out.append({"q": q, "langue": lg, "type": "generale"})
    if categorie:
        for lg in langues:
            mot = CATEGORIES.get(categorie, {}).get(lg) or CATEGORIES.get(categorie, {}).get("fr") or categorie
            nom = (NOMS[territoire_id].get(lg) or NOMS[territoire_id]["fr"])[0]
            terme = LIVRAISON.get(lg, LIVRAISON["fr"])[0]
            ajoute(f'{mot} "{nom}" "{terme}"', lg)
        # les spécialisées passent devant les générales : c'est ce que l'utilisateur a demandé
        spec = [x for x in out if x["type"] == "specialisee"]
        gen = [x for x in out if x["type"] == "generale"]
        out = spec + gen
    return out[:maximum]


# --------------------------------------------------------------------------
# Recherche (SerpApi) — erreurs rendues sous forme de messages
# --------------------------------------------------------------------------

class ErreurRecherche(Exception):
    def __init__(self, genre, message):
        super().__init__(message)
        self.genre = genre      # cle_absente | quota | erreur_api | reseau
        self.message = message


def serpapi_recherche(q, cle, session=requests, **extra):
    if not cle:
        raise ErreurRecherche("cle_absente", "Clé SerpApi absente (secret SERPAPI_KEY du dépôt GitHub) : aucune recherche lancée.")
    try:
        r = session.get(SERPAPI, params={"engine": "google", "q": q, "num": 10, "api_key": cle, **extra}, timeout=40)
    except Exception as e:
        raise ErreurRecherche("reseau", f"SerpApi injoignable ({type(e).__name__}).")
    try:
        data = r.json()
    except Exception:
        data = {}
    msg = str(data.get("error") or "")
    if r.status_code == 429 or re.search(r"run out of searches|limit|quota|exceeded", msg, re.I):
        raise ErreurRecherche("quota", "Quota SerpApi épuisé" + (f" ({msg})" if msg else "") + ".")
    if r.status_code in (401, 403) or re.search(r"invalid api key|api key", msg, re.I):
        raise ErreurRecherche("cle_absente", "Clé SerpApi refusée (invalide ou désactivée).")
    if r.status_code >= 400 or msg:
        raise ErreurRecherche("erreur_api", f"Erreur SerpApi {r.status_code}" + (f" : {msg[:160]}" if msg else "") + ".")
    return [{"titre": x.get("title"), "url": x.get("link"), "extrait": x.get("snippet")}
            for x in (data.get("organic_results") or []) if x.get("link")]


# Sites qui ne sont pas des boutiques d'origine : moteurs, réseaux sociaux, transporteurs,
# réexpéditeurs, forums, administrations.
HOTES_ECARTES = re.compile(
    r"(^|\.)(pagesjaunes|infogreffe|pappers|kompass|societe|yelp|tripadvisor|google|bing|facebook|instagram|youtube|tiktok|pinterest|linkedin|twitter|x|reddit|wikipedia|"
    r"quora|medium|laposte|colissimo|chronopost|dhl|ups|fedex|usps|royalmail|ems|colisexpat|easy-delivery|"
    r"mondialrelay|shopify|woocommerce|trustpilot|gouv|douane|service-public|europa)\.", re.I)


def hote(u):
    try:
        return urllib.parse.urlparse(u).netloc.lower().removeprefix("www.")
    except Exception:
        return ""


def site_de(u):
    p = urllib.parse.urlparse(u)
    return f"{p.scheme}://{p.netloc}"


# --------------------------------------------------------------------------
# Analyse d'une page, destination par destination
# --------------------------------------------------------------------------

def _motif_noms(tid):
    noms = {plat(n) for lg in NOMS[tid].values() for n in lg}
    return re.compile("|".join(re.escape(n) for n in sorted(noms, key=len, reverse=True)))


MOTIFS = {tid: _motif_noms(tid) for tid in NOMS}

CONTEXTE = re.compile(
    r"livr|exp[eé]di|envoi|\bport\b|colis|transport|d[eé]lai|frais|tarif|ship|deliver|postage|post\b|rate|"
    r"versand|liefer|env[ií]o|spedi|verzend|entrega|送料|配送|costo|cost|prix|price|\bems\b|\d\s?(?:€|eur|usd|jpy|gbp|cad|aud|chf|xpf|\$|£|¥|円)", re.I)
# Refus nets : empêchent toujours la confirmation.
NEG_FORT = re.compile(
    r"do(?:es)? not (?:ship|deliver)|don.t ship|cannot ship|can.t ship|unable to (?:ship|deliver)|we do not|"
    r"ne livrons? pas|pas de livraison|nicht (?:nach|an)|kein(?:e)? (?:versand|lieferung)|no (?:enviamos|realizamos)|"
    r"non (?:spediamo|effettuiamo)|niet (?:naar|verzonden)|n[aã]o (?:enviamos|entregamos)|できません|不可", re.I)
# Formules plus faibles (« exclu », « sauf », « not available ») : exclusion, sauf si la même
# phrase donne un tarif ou un délai chiffré (« EMS 3 200 JPY, surface mail not available ») :
# la phrase est alors mixte et reste « à vérifier ».
NEG_FAIBLE = re.compile(
    r"not (?:available|eligible)|\bexcluding\b|except\b|\bexclud\w*|restricted|\bhors\b|\bsauf\b|\bexclu(?:s|e|es)?\b|ausgenommen|"
    r"excepto|salvo|escluso|exceto|除く", re.I)
# « hors frais de livraison », « excluding VAT » : réserve sur le PRIX, pas une exclusion de destination.
QUALIF_PRIX = re.compile(
    r"\bhors (?:frais|taxes?|tva|ht|droits|douane|port|livraison|options?|supplements?)\b[^.;,:]{0,30}|"
    r"\bexcluding (?:vat|tax(?:es)?|duties|shipping|delivery|fees|postage)\b|\bexclusive of (?:vat|tax(?:es)?|shipping)\b", re.I)
# Une livraison proposée par la boutique : verbe ou nom de livraison/expédition (« délivrance » n'en est pas une).
LIVRE = re.compile(
    r"\blivr|\bexpedi|\benvoi (?:d.un |de la |des |du |de votre |de vos )?(?:colis|commandes?|produits?|articles?|marchandises?)|\benvoy\w+ (?:vos |votre |les |la |le |l.)?(?:colis|commandes?|produits?|articles?|marchandises?)|\bship|\bdeliver|\bversand|\bliefer|\benvio|\bspedi|\bverzend|\bentrega|送料|配送|"
    r"\bcolis\b|\bpostage", re.I)
# Montant ou transporteur : une phrase de tarif postal compte aussi (« EMS 3 200 JPY »).
TARIF_POSTAL = re.compile(r"\bems\b|frais de port|\bport (?:offert|gratuit)", re.I)
ZONES_LOCALES = re.compile(r"grande.?terre|petite.?terre|toute l.?ile|sur l.?ile|chantier|mamoudzou|a domicile|sur place", re.I)
TLD_TERRITOIRE = {0: "mq", 1: "gp", 2: "gf", 3: "re", 4: "yt", 7: "pm", 8: "pf", 9: "nc", 10: "wf"}
MONDIAL = re.compile(
    r"worldwide|world wide|ship(?:s|ping)? (?:internationally|globally)|international shipping|"
    r"livraison (?:mondiale|internationale)|weltweit|todo el mundo|en todo el mundo|in tutto il mondo|"
    r"wereldwijd|todo o mundo|全世界|世界中", re.I)
RESTRICTION = re.compile(
    r"minimum|min\.|surcharge|suppl[eé]ment|duties|taxes?|customs|douane|oversized|volumineux|hazard|"
    r"dangerous|lithium|batter|ems\b|air ?mail|surface|only|uniquement|seulement|octroi", re.I)


POIDS_MAX = re.compile(r"(?:max(?:imum|\.)?|jusqu.?\W+a|limit[eé]\w*|au.?dela|sup[eé]rieur\w*|plus de|d[eé]passant|up to|over)\D{0,25}(\d+(?:[.,]\d+)?)\s?kg|(\d+(?:[.,]\d+)?)\s?kg\D{0,12}(?:max|maximum)", re.I)
MINIMUM = re.compile(r"(?:commande|achat|panier)\s+minimum|minimum\s+(?:de\s+)?(?:commande|achat|panier)|minimum order", re.I)
LIMITE_ZONE = re.compile(r"uniquement|seulement|exclusivement|only|grande.?terre|petite.?terre|hors\s+(?:zone|[iî]le)", re.I)


def conditions_livraison(brut, p):
    """Conditions de LIVRAISON lues dans une phrase de livraison : zone desservie, poids maximum, devis,
    minimum de commande, supplément. Une phrase sans mot de livraison (données personnelles, fidélité…) n'en donne aucune."""
    if not (LIVRE.search(p) or TARIF_POSTAL.search(p)):
        return []
    out = []
    m = POIDS_MAX.search(p)
    if m:
        out.append(f"poids maximum : {(m.group(1) or m.group(2)).replace(',', '.')} kg")
    if "devis" in p:
        out.append("livraison sur devis")
    if re.search(r"livr\w*\W+(?:\w+\W+){0,3}chantier", p):
        out.append("livraison sur chantier")
    if re.search(r"grande.?terre", p) and not re.search(r"petite.?terre", p):
        out.append("livraison limitée à la Grande-Terre")
    elif LIMITE_ZONE.search(p):
        out.append(brut[:160])
    if MINIMUM.search(p):
        out.append("minimum de commande : " + brut[:140])
    if re.search(r"surcharge|suppl[eé]ment|volumineux|encombrant|hazard|dangerous|lithium|batter", p):
        out.append(brut[:160])
    return out


def menu_probable(phrase):
    """Liste de pays avec devises, ou phrase démesurée : un menu, pas une promesse de livraison."""
    devises = re.findall(r"\((?:eur|usd|gbp|cad|aud|chf|jpy|nzd)\b|[€$£¥]\)", phrase, re.I)
    return len(devises) >= 3 or len(phrase) > 600


INTRO_LISTE_EXCL = re.compile(
    r"(?:except|excluding|do(?:es)? not (?:ship|deliver)|don.t ship|cannot ship|not available (?:in|for|to)|"
    r"ne livrons? pas|sauf|hors|nicht nach|ausgenommen)[^\n]{0,120}(?:below|following|listed|:|ci-dessous|suivants?|"
    r"suivante?s?|folgend)", re.I)


def listes_exclusion(texte):
    """Pays rangés un par ligne sous une phrase du type « nous livrons partout sauf : ».
    L'introduction peut être coupée en plusieurs lignes par la mise en forme (gras, liens).
    Rend {tid: extrait}."""
    trouve = {}
    lignes = [re.sub(r"\s+", " ", l).strip() for l in texte.split("\n")]
    lignes = [l for l in lignes if l]              # les lignes vides n'apportent rien
    i = 0
    while i < len(lignes):
        intro = " ".join(lignes[max(0, i - 2):i + 1])
        if len(lignes[i]) < 300 and INTRO_LISTE_EXCL.search(intro) and (
                i + 1 < len(lignes) and len(lignes[i + 1]) <= 60):
            j = i + 1
            while j < len(lignes) and j - i <= 300 and len(lignes[j]) <= 60:
                pit = plat(lignes[j])
                for tid, m in MOTIFS.items():
                    if m.search(pit) and tid not in trouve:
                        trouve[tid] = (intro[-170:] + " … " + lignes[j])[:260]
                j += 1
            i = j
        else:
            i += 1
    return trouve


METHODE_LIGNE = re.compile(r"^([A-Za-z][\w .\-/()]{1,40}):\s*(available|yes|oui|disponible|no|non|not available|n/a)\.?$", re.I)
PRIX = re.compile(r"[¥€$£]\s?\d[\d,. ]*|\d[\d,. ]*\s?(?:円|yen|jpy|eur|usd|€)", re.I)


def blocs_pays(texte):
    """Pays suivi de lignes « Méthode : Available / No » (page de méthodes d'expédition par pays).
    Rend {tid: (oui, extrait, restrictions)}."""
    lignes = [re.sub(r"\s+", " ", l).strip() for l in texte.split("\n")]
    lignes = [l for l in lignes if l]
    fusion, k = [], 0
    while k < len(lignes):           # « DHL: » puis « No » sur deux lignes (balise en ligne) : on recolle
        if lignes[k].endswith(":") and k + 1 < len(lignes) and len(lignes[k + 1]) < 20:
            fusion.append(lignes[k] + " " + lignes[k + 1])
            k += 2
        else:
            fusion.append(lignes[k])
            k += 1
    lignes = fusion
    trouve = {}
    for i, l in enumerate(lignes):
        if len(l) > 40 or METHODE_LIGNE.match(l):
            continue
        tids = [tid for tid, m in MOTIFS.items() if m.fullmatch(plat(l))]
        if not tids:
            continue
        meths = []
        for x in lignes[i + 1:i + 7]:
            mm = METHODE_LIGNE.match(x)
            if not mm:
                break
            meths.append((mm.group(1).strip(), mm.group(2).lower()))
        if len(meths) < 2:
            continue
        ok = [n for n, v in meths if v in ("available", "yes", "oui", "disponible")]
        non = [n for n, v in meths if n not in ok]
        extrait = l + " — " + " ; ".join(f"{n} : {v}" for n, v in meths)
        for tid in tids:
            trouve.setdefault(tid, (bool(ok), extrait[:260], [f"{n} : non disponible" for n in non][:4]))
    return trouve


def tarif_selection(texte, tid):
    """Page de calculateur dont la destination sélectionnée est `tid` et qui affiche des prix."""
    m = PRIX.search(texte)
    if not m:
        return None, []
    ligne = re.sub(r"\s+", " ", texte[max(0, m.start() - 60):m.end() + 40]).strip()
    lignes = [re.sub(r"\s+", " ", x).strip() for x in texte.split("\n")]
    lignes = [x for x in lignes if x]
    indispo = []
    for i, x in enumerate(lignes):
        if re.match(r"not available\.?$", x, re.I) and i > 0:
            indispo.append(lignes[i - 1][:40] + " : non disponible")
        elif re.search(r"not available", x, re.I) and len(x) < 80:
            indispo.append(x)
    return ("Tarif affiché pour la destination sélectionnée : " + ligne)[:260], indispo[:3]


def analyse_texte(texte, menu_texte, url, hote_site, selection=None, local=None):
    """Rend {tid: {positifs, exclusions, vagues, menus, restrictions}} pour cette page."""
    res = {tid: {"pos": [], "excl": [], "vague": [], "menu": [], "restr": []} for tid in NOMS}
    for tid, ex in listes_exclusion(texte).items():
        res[tid]["excl"].append(ex)
    for tid, (oui, ex, restr) in blocs_pays(texte).items():
        res[tid]["pos" if oui else "excl"].append(ex)
        res[tid]["restr"] += restr
    if selection is not None:
        ex, indispo = tarif_selection(texte, selection)
        if ex:
            res[selection]["pos"].append(ex)
            res[selection]["restr"] += indispo
    global_excl = []
    global_vague = []

    for ph in phrases(texte):
        brut = re.sub(r"\s+", " ", ph)
        p = plat(ph)
        pn = QUALIF_PRIX.sub(" ", p)               # texte servant à chercher des refus
        a_global_excl = any(re.search(x, p) for x in EXCLUSIONS)
        a_global_pos = any(re.search(g, p) for g in GLOBAL_POSITIF) or bool(MONDIAL.search(p))
        if a_global_excl:
            global_excl.append(brut[:260])
        elif a_global_pos:
            global_vague.append(brut[:260])
        for tid, m in MOTIFS.items():
            if not m.search(p):
                continue
            if menu_probable(brut):
                res[tid]["menu"].append(brut[:260])
            elif NEG_FORT.search(pn) or a_global_excl or (NEG_FAIBLE.search(pn) and not re.search(r"\d", pn)):
                res[tid]["excl"].append(brut[:260])
            elif NEG_FAIBLE.search(pn):
                res[tid]["vague"].append(brut[:260])
                res[tid]["restr"].append("phrase mixte (tarif + « non disponible ») : " + brut[:160])
            elif "?" in brut:                          # question de FAQ : pas une promesse de la boutique
                res[tid]["vague"].append(brut[:260])
            elif livraison_pres_du_territoire(pn, tid) and not nom_propre_territoire(brut, tid):
                res[tid]["pos"].append(brut[:260])
                if local == tid:
                    res[tid]["restr"] += restrictions_locales(p)
            elif CONTEXTE.search(p):                   # « délai », « frais », « prix » seuls : pas assez
                res[tid]["vague"].append(brut[:260])
            else:
                res[tid]["vague"].append(brut[:260])
            if not menu_probable(brut):
                res[tid]["restr"] += conditions_livraison(brut, p)

    # Zone de livraison qui nomme le territoire, ou ligne de barème avec un tarif pour ce territoire,
    # sur une page de livraison / CGV dont le texte annonce une livraison (la ligne peut suivre l'annonce).
    if PAGE_LIVRAISON.search(url or "") and LIVRE.search(QUALIF_PRIX.sub(" ", plat(texte))):
        liste = phrases(texte)
        for i, ph in enumerate(liste):
            brut = re.sub(r"\s+", " ", ph)
            p = plat(ph)
            if len(brut) > 400 or "?" in brut or menu_probable(brut) or NEG_FORT.search(p) or any(re.search(x, p) for x in EXCLUSIONS):
                continue
            avant = " ".join(plat(x) for x in liste[max(0, i - 2):i + 1])
            for tid, m in MOTIFS.items():
                mm = m.search(p)
                if not mm or res[tid]["pos"] or res[tid]["excl"]:
                    continue
                if NEG_FAIBLE.search(QUALIF_PRIX.sub(" ", p)):
                    continue
                zone = LIVRE.search(QUALIF_PRIX.sub(" ", avant)) and (":" in brut or re.search(r"\b(?:dom|om1|om2|outre.?mer|dom.?tom)\b", p))
                prix = re.search(r"\d+(?:[.,]\d+)?\s?(?:€|eur\b|euros?)", p[max(0, mm.start() - 80):mm.end() + 80])
                if zone or prix:
                    res[tid]["pos"].append(brut[:260])
                    res[tid]["restr"] += conditions_livraison(brut, p)

    # Boutique installée sur place : « Livraison sur toute la Grande-Terre » ne nomme pas toujours l'île.
    if local is not None:
        for ph in phrases(texte):
            brut = re.sub(r"\s+", " ", ph)
            p = plat(ph)
            if "?" not in brut and len(brut) < 300 and livraison_et_zone_proches(QUALIF_PRIX.sub(" ", p)) \
                    and not NEG_FORT.search(p):
                res[local]["pos"].append(brut[:260])
                res[local]["restr"] += restrictions_locales(p)

    # Territoires vus seulement dans les menus déroulants / listes de pays (<select>, <option>)
    pm = plat(menu_texte)
    for tid, m in MOTIFS.items():
        if m.search(pm):
            res[tid]["menu"].append("territoire présent dans un menu déroulant de pays")
    for d_ in res.values():                      # la phrase qui parle de « la livraison » passe avant celle qui la cite en passant
        d_["pos"].sort(key=lambda x: 0 if DEBUT_LIVRAISON.search(x) else 1)
    return res, global_excl, global_vague


PAGE_LIVRAISON = re.compile(r"livraison|shipping|expedition|exp[eé]dition|delivery|frais.?de.?port|\bcgv\b|conditions.?g[eé]n[eé]rales.?de.?vente|terms|tarif", re.I)
DEBUT_LIVRAISON = re.compile(r"^\W*(?:les |la |nos |toutes? les )?(?:livraisons?|exp[eé]ditions?|nous livrons|we (?:ship|deliver)|delivery|shipping)\b", re.I)
DISTANCE_LIVRAISON = 220
GENERIQUE = re.compile(r"principalement|g[eé]n[eé]ralement|habituellement|le plus souvent|en r[eè]gle g[eé]n[eé]rale|notamment|mainly|usually|generally", re.I)


MOTS_NON_MARQUE = re.compile(r"^(?:livraison|livr\w+|exp[eé]di\w+|envoi|vers|sur|pour|dans|en|[àa]|au|aux|de|du|des|la|le|les|et|ou|partout|tout|toute|toutes|ile|[îi]le)$", re.I)


def nom_propre_territoire(brut, tid):
    """Vrai si toutes les mentions du territoire sont collées à un nom propre (« Diam Mayotte », « CDL Réunion »)."""
    noms = [re.escape(n) for n in NOMS[tid]["fr"]]
    trouve = False
    for m in re.finditer(r"(\S+)\s+(?:" + "|".join(noms) + r")\b", brut):
        trouve = True
        mot = m.group(1).strip("«»\"'(),.:;")
        if not (mot[:1].isupper() and len(mot) >= 2 and not MOTS_NON_MARQUE.match(mot)):
            return False
    return trouve and len(re.findall("|".join(noms), brut)) == len(re.findall(r"\S+\s+(?:" + "|".join(noms) + r")\b", brut))


def livraison_pres_du_territoire(p, tid):
    """La phrase (texte « plat ») nomme le territoire à moins de 150 caractères d'un mot de livraison."""
    for m in MOTIFS[tid].finditer(p):
        zone = p[max(0, m.start() - DISTANCE_LIVRAISON):m.end() + DISTANCE_LIVRAISON]
        if LIVRE.search(QUALIF_PRIX.sub(" ", zone)) or TARIF_POSTAL.search(zone):
            return True
    return False


def livraison_et_zone_proches(p, distance=60):
    """Un mot de livraison et une zone locale (Grande-Terre, chantier…) à moins de 60 caractères l'un de l'autre."""
    for z in ZONES_LOCALES.finditer(p):
        if LIVRE.search(p[max(0, z.start() - distance):z.end() + distance]):
            return True
    return False


def restrictions_locales(p):
    """Réserves lisibles dans la phrase de livraison d'une boutique installée sur place (texte déjà « plat »)."""
    r = []
    if re.search(r"grande.?terre", p) and not re.search(r"petite.?terre", p):
        r.append("livraison limitée à la Grande-Terre")
    if re.search(r"livr\w*\W+(?:\w+\W+){0,3}chantier", p):
        r.append("livraison sur chantier")
    if "devis" in p:
        r.append("sur devis")
    return r


LIEU = r"([A-ZÉÈÀ][\wÉÈÀéèêôîïç'’-]+(?:[ -][A-ZÉÈÀ][\wéèêôîïç'’-]+){0,2})"
FAUX_LIEUX = re.compile(r"^(?:colis|commande|commandes|r[eé]exp[eé]dition|livraison|expedition|exp[eé]dition|dom|dom-tom|outre|notre|nos|votre|vous|la|le|les|nous|produits?|frais|stock)\b", re.I)
# « expédié depuis (notre entrepôt de) Lyon » : un verbe d'expédition + « depuis » (ou « d' »), jamais un simple « de »
EXPEDITION = re.compile(
    r"(?i:(?:exp[eé]di\w*|envoy\w*)\s+(?:depuis|d['’])\s*"
    r"(?:notre\s+|nos\s+|l['’]\s*)?(?:entrep[oô]ts?|magasin|boutique|atelier|usine|si[eè]ge)?\s*(?:(?:situ[eé]e?s?|bas[eé]e?s?)\s+)?(?:(?:[àa]|en|au|aux|de|d['’])\s+)?(?:la\s+|le\s+|les\s+)?)" + LIEU)
EXPEDITION2 = re.compile(r"(?i:(?:notre\s+)?entrep[oô]t\s+(?:(?:situ[eé]|bas[eé])\s+)?(?:[àa]|en|au|aux)\s+)" + LIEU)


def lieu_expedition(textes):
    """Lieu d'expédition seulement s'il est écrit sur le site (« expédié depuis notre entrepôt de Lyon ») ; sinon None."""
    for t in textes:
        for ph in phrases(t):
            m = EXPEDITION.search(ph) or EXPEDITION2.search(ph)
            if m:
                lieu = m.group(1).strip(" -'’")
                if lieu and not FAUX_LIEUX.match(lieu):
                    return lieu
    return None


def est_local(tid, nom, hote_site):
    """Boutique installée sur le territoire : extension du pays (.yt…) ou « … à Mayotte » dans son titre."""
    tld = TLD_TERRITOIRE.get(tid)
    if tld and (hote_site or "").endswith("." + tld):
        return True
    return bool(re.search(r"\b(?:a|en|au|aux)\s+(?:" + MOTIFS[tid].pattern + ")", plat(nom or "")))


PREFIXES_ALERTE = ("contradiction", "territoire vu seulement", "mention générale", "phrase mixte")


def separe_alertes(liste):
    """Restrictions de livraison d'un côté ; avertissements du robot (contradiction, simple menu…) de l'autre."""
    restr = [x for x in liste if not x.startswith(PREFIXES_ALERTE)]
    alertes = [x for x in liste if x.startswith(PREFIXES_ALERTE)]
    return restr, alertes


def pays_expedition(textes):
    for t in textes:
        m = re.search(r"(?:ships? from|shipped from|dispatched from|exp[eé]di[eé]e?s? depuis|envoy[eé]e?s? depuis|"
                      r"versand aus|enviado desde)\s+(?:the\s+)?([A-ZÀ-Ý][\wÀ-ÿ\-]+(?:\s[A-ZÀ-Ý][\wÀ-ÿ\-]+)?)", t)
        if m:
            return m.group(1).strip()
    return None


PAGES_COURANTES = ["/policies/shipping-policy", "/pages/shipping-policy", "/pages/shipping", "/shipping",
                   "/shipping-policy", "/livraison", "/pages/livraison", "/faq", "/cgv",
                   "/conditions-generales-de-vente", "/versand", "/envios"]
MOTS_SUPPL = ["versand", "lieferung", "versandkosten", "envio", "envío", "spedizione", "verzending",
              "shipping-rates", "shipping rates", "international", "delivery", "payment-shipping",
              "配送", "送料", "guide", "help"]


def verifie_site(url_site, url_serp, tid_cible, SiteClasse=Site, deduire_local=True):
    """Lit le site officiel et rend un dossier par destination. N'écrit rien."""
    base = site_de(url_site)
    site = SiteClasse(base)
    rap = {"site": base, "hote": hote(base), "nom": None, "pays_expedition": None,
           "pages_lues": [], "incidents": [], "destinations": {}}
    etat, html = site.get(base + "/")
    soup = BeautifulSoup(html, "html.parser") if etat == "ok" and html else None
    if soup is None:
        rap["incidents"].append(f"accueil injoignable ({etat})")
    elif soup.title and soup.title.string:
        rap["nom"] = re.sub(r"\s+", " ", soup.title.string).strip()[:120]
    local = tid_cible if deduire_local and est_local(tid_cible, rap["nom"], rap["hote"]) else None   # deduire_local=False : ni extension (.nc…) ni « à Mayotte » ne servent à déduire une livraison
    rap["local"] = local is not None
    if soup is not None:
        rap["texte_accueil"] = re.sub(r"\s+", " ", soup.get_text(" "))[:4000]

    cibles = []
    if url_serp and hote(url_serp) == hote(base):
        cibles.append(url_serp.split("#")[0])
    if soup is not None:
        mots = list(inspecte.MOTS_PAGE_LIVRAISON) + MOTS_SUPPL
        cibles += liens_utiles(soup, base, mots)
    cibles += [base + c for c in PAGES_COURANTES]
    vus, pages = set(), []
    for u in cibles:
        if u in vus:
            continue
        vus.add(u)
        pages.append(u)
        if len(pages) >= MAX_PAGES + (1 if url_serp else 0):
            break

    brut = {tid: {"pos": [], "excl": [], "vague": [], "menu": [], "restr": []} for tid in NOMS}
    texte_par_url = {}                       # texte de chaque page lue (pour garder le contexte de la phrase de preuve)
    sources = {tid: {} for tid in NOMS}      # genre -> première url
    g_excl, g_vague = [], []
    textes = []
    pages_avec = [(base + "/", soup)] if soup is not None else []
    for u in pages:
        e, h = site.get(u)
        if e != "ok" or not h:
            continue
        s = BeautifulSoup(h, "html.parser")
        pages_avec.append((u, s))
    selections = {}
    suivis = 0
    i = 0
    while i < len(pages_avec) and suivis < 4:       # calculateurs de frais : suit le lien, puis choisit la destination
        u0, s0 = pages_avec[i]
        i += 1
        for a in s0.find_all("a", href=True):
            h = a["href"]
            if re.search(r"region\.php|calculat|simulat|shipping-rates|tarifs?-livraison", h, re.I):
                cible = urllib.parse.urljoin(u0, h.split("#")[0])
                if hote(cible) == hote(base) and cible not in vus and suivis < 4:
                    vus.add(cible)
                    suivis += 1
                    e, h2 = site.get(cible)
                    if e == "ok" and h2:
                        pages_avec.append((cible, BeautifulSoup(h2, "html.parser")))
        for f in s0.find_all("form"):
            if (f.get("method") or "get").lower() != "get":
                continue
            for sel in f.find_all("select"):
                for opt in sel.find_all("option"):
                    po = plat(opt.get_text(" "))
                    if opt.get("value") and MOTIFS[tid_cible].fullmatch(po) and suivis < 4:
                        champs = {x.get("name"): x.get("value", "") for x in f.find_all("input", attrs={"type": "hidden"}) if x.get("name")}
                        champs[sel.get("name")] = opt.get("value")
                        base_form = urllib.parse.urljoin(u0, f.get("action") or u0.split("?")[0])
                        cible = base_form + "?" + urllib.parse.urlencode(champs)
                        if cible not in vus:
                            vus.add(cible)
                            suivis += 1
                            e, h2 = site.get(cible)
                            if e == "ok" and h2:
                                pages_avec.append((cible, BeautifulSoup(h2, "html.parser")))
                                selections[cible] = tid_cible
    for u, s in pages_avec:
        menus = " ".join(o.get_text(" ") for o in s.find_all(["select", "option"]))
        for tag in s.find_all(["select", "script", "style", "noscript"]):
            tag.decompose()
        txt = s.get_text("\n")
        textes.append(txt)
        texte_par_url[u] = txt
        if os.environ.get('DECOUVRE_APERCU') and re.search(r'martinique', txt, re.I):
            k = re.search(r'martinique', txt, re.I).start()
            rap.setdefault('apercu', []).append(repr(txt[max(0, k - 400):k + 60]))
        rap["pages_lues"].append(u)
        res, ge, gv = analyse_texte(txt, menus, u, rap["hote"], selections.get(u), local)
        for tid, d in res.items():
            for genre, liste in d.items():
                for ph in liste:
                    brut[tid][genre].append(ph)
                    sources[tid].setdefault(genre, u)
        g_excl += [(x, u) for x in ge]
        g_vague += [(x, u) for x in gv]
    rap["pays_expedition"] = pays_expedition(textes)
    rap["expedition_depuis"] = lieu_expedition(textes)
    DROM = {0, 1, 2, 3, 4}

    for tid in NOMS:
        d, src = brut[tid], sources[tid]
        restr = list(dict.fromkeys(d["restr"]))[:3]
        if d["excl"] or (tid in DROM and g_excl):
            ph = d["excl"][0] if d["excl"] else g_excl[0][0]
            u = src.get("excl") if d["excl"] else g_excl[0][1]
            statut = "a_verifier" if d["pos"] else "exclu"
            if d["pos"]:
                restr = ["contradiction : une phrase annonce la livraison, une autre l'exclut"] + restr
            dossier = {"statut": statut, "preuve_url": u, "extrait": ph, "restrictions": restr}
        elif d["pos"]:
            dossier = {"statut": "confirme", "preuve_url": src["pos"], "extrait": d["pos"][0], "restrictions": restr}
        elif d["menu"]:
            dossier = {"statut": "a_verifier", "preuve_url": src.get("menu"), "extrait": d["menu"][0],
                       "restrictions": ["territoire vu seulement dans un menu / une liste de pays"] + restr}
        elif d["vague"]:
            dossier = {"statut": "a_verifier", "preuve_url": src.get("vague"), "extrait": d["vague"][0], "restrictions": restr}
        elif g_vague and (tid in DROM or tid == tid_cible):
            dossier = {"statut": "a_verifier", "preuve_url": g_vague[0][1], "extrait": g_vague[0][0],
                       "restrictions": ["mention générale (« DOM-TOM », « livraison mondiale ») sans nom de territoire"]}
        else:
            dossier = {"statut": "aucune_preuve", "preuve_url": None, "extrait": None, "restrictions": []}
        dossier["restrictions"], dossier["alertes"] = separe_alertes(dossier.get("restrictions") or [])
        dossier["verifie_le"] = date.today().isoformat()
        if dossier["statut"] == "confirme" and dossier.get("extrait"):          # contexte lu EN MÊME TEMPS que la phrase (pas une seconde lecture)
            pg = plat(texte_par_url.get(dossier["preuve_url"], ""))
            k = position_phrase(pg, plat(dossier["extrait"]))
            dossier["contexte_avant"] = pg[max(0, k - 500):k] if k >= 0 else None
        rap["destinations"][tid] = dossier
    return rap


# --------------------------------------------------------------------------
# Lots
# --------------------------------------------------------------------------

def maintenant():
    return datetime.now(timezone.utc).isoformat()


def traite_lot(base, lot, cle_serpapi, recherche=serpapi_recherche, verifie=verifie_site):
    """Traite un lot en attente. Rend le dossier du lot ; ne lève jamais d'exception."""
    lid = lot["id"]
    base.patch("lots_decouverte", {"id": f"eq.{lid}"}, {"statut": "en_cours", "demarre_le": maintenant()})
    erreurs, nb_req, nb_res = [], 0, 0
    resultats = {}      # hote -> (url_site, url_serp)
    statut, quota = "termine", False
    try:
        tid = int(lot["territoire_id"])
        langues = [l for l in (lot.get("langues") or ["fr", "en"]) if l in LANGUES] or ["fr", "en"]
        reqs = requetes(tid, lot.get("categorie"), langues)
        for r in reqs:
            try:
                liste = recherche(r["q"], cle_serpapi)
            except ErreurRecherche as e:
                erreurs.append(f"{r['q']} → {e.message}")
                if e.genre in ("cle_absente", "quota"):
                    quota = quota or e.genre == "quota"
                    break           # inutile d'insister : même cause pour toutes les requêtes
                continue
            nb_req += 1
            for x in liste:
                nb_res += 1
                h = hote(x["url"])
                if h and not HOTES_ECARTES.search(h) and h not in resultats:
                    resultats[h] = (site_de(x["url"]), x["url"])
        if not nb_req:
            statut = "erreur"
        elif erreurs:
            statut = "partiel"

        connues = {hote(b["url"]): b for b in base.get("boutiques", select="id,nom,url")}
        livres = {}
        for b in base.get("livraisons", select="boutique_id,territoire_id,statut"):
            livres.setdefault(b["boutique_id"], {})[b["territoire_id"]] = b["statut"]
        propositions = deja = sans_preuve = 0
        for h, (u_site, u_serp) in list(resultats.items())[:MAX_CANDIDATS]:
            try:
                rap = verifie(u_site, u_serp, tid)
            except Exception as e:
                erreurs.append(f"{h} → vérification impossible ({type(e).__name__})")
                continue
            dest = rap["destinations"]
            if all(d["statut"] == "aucune_preuve" for d in dest.values()):
                sans_preuve += 1
                continue
            existante = connues.get(h)
            if existante and livres.get(existante["id"], {}).get(tid) == "confirme" \
                    and dest[tid]["statut"] in ("confirme", "aucune_preuve"):
                deja += 1
                continue
            ligne = {"lot_id": lid, "site": rap["site"], "hote": h, "nom": rap["nom"],
                     "boutique_id": existante["id"] if existante else None,
                     "pays_expedition": rap["pays_expedition"], "territoire_id": tid,
                     "categories": [lot["categorie"]] if lot.get("categorie") else [],
                     "destinations": {str(k): v for k, v in dest.items() if v["statut"] != "aucune_preuve"},
                     "pages_lues": rap["pages_lues"], "incidents": rap["incidents"],
                     "statut": "a_valider", "cree_le": maintenant()}
            base.post("decouvertes", ligne, rendre=False)
            propositions += 1
        message = (f"{nb_req}/{len(reqs)} requêtes réussies, {nb_res} résultats, {len(resultats)} sites distincts ; "
                   f"{propositions} proposition(s), {deja} déjà confirmée(s) dans l'annuaire, {sans_preuve} sans preuve.")
    except Exception as e:      # jamais d'exception vers l'appelant : le message va dans le lot
        statut = "erreur"
        message = f"Plantage de la découverte : {type(e).__name__}: {e}"
    if erreurs:
        message += " Problèmes : " + " | ".join(erreurs[:5])
    base.patch("lots_decouverte", {"id": f"eq.{lid}"},
               {"statut": statut, "message": message[:1500], "nb_requetes": nb_req,
                "nb_resultats": nb_res, "fini_le": maintenant()})
    return {"id": lid, "statut": statut, "message": message}


def traite_tous(base, cle):
    lots = base.get("lots_decouverte", select="*", statut="eq.en_attente", order="id", limit="3")
    if not lots:
        print("Aucun lot de découverte en attente.")
    for lot in lots:
        print(json.dumps(traite_lot(base, lot, cle), ensure_ascii=False))


# --------------------------------------------------------------------------
# Essai à blanc : recherche + lecture des pages marchandes, sortie en tableau.
# Ne dépend ni de l'admin ni des nouvelles tables ; n'écrit RIEN (annuaire lu seulement).
# --------------------------------------------------------------------------

SUPABASE_URL = "https://mhjwzcftxcbkgoclxvtp.supabase.co/rest/v1"
# Clé publique « publishable » (la même que celle du site, lecture seule soumise aux règles de la base).
CLE_LECTURE = os.environ.get("DECOUVRE_CLE_LECTURE", "sb_publishable_DafJ7MQeazZQct5PrYRnSA_dS9inKZz")


def lit_annuaire(session=requests):
    h = {"apikey": CLE_LECTURE, "Authorization": "Bearer " + CLE_LECTURE}
    b = session.get(f"{SUPABASE_URL}/boutiques?select=id,nom,url,lien_echecs,categories&limit=1000", headers=h, timeout=40).json()
    lv = session.get(f"{SUPABASE_URL}/livraisons?select=boutique_id,territoire_id,statut&limit=5000", headers=h, timeout=40).json()
    if not isinstance(b, list) or not isinstance(lv, list):
        raise RuntimeError("annuaire illisible")
    return b, lv


def _cellule(t):
    return re.sub(r"\s+", " ", str(t or "")).replace("|", "/").strip()


SYNONYMES_FR = {
    "Outillage": ["outillage", "quincaillerie", "électroportatif", "outils professionnels",
                  "matériel de bricolage", "outillage atelier", "perceuse visseuse"],
}
TERMES_PREUVE_FR = ["livraison", "frais de livraison", "conditions de livraison", "expédition"]
LOCALES_FR = {"Outillage": ['quincaillerie "{nom}" magasin', 'outillage "{nom}" boutique en ligne']}
# Vocabulaire d'une boutique d'outillage (sert à écarter les sites qui n'en vendent pas)
TERMES_OUTILLAGE = re.compile(
    r"outillage|quincaillerie|[ée]lectroportatif|bricolage|\boutils?\b|perceuse|visseuse|meuleuse|tron[cç]onneuse|"
    r"tournevis|\bscie\b|ponceuse|compresseur|\btools?\b|power tools?|hardware|werkzeug|herramientas|"
    r"foret|mèche|cl[ée] à|\bmarteau|\bpince\b|\bétabli", re.I)


def requetes_ciblees(tid, categorie, maximum=12):
    """Requêtes françaises : catégorie (et synonymes) + territoire + preuve de livraison ; puis boutiques locales."""
    nom = NOMS[tid]["fr"][0]
    syn = SYNONYMES_FR.get(categorie) or [CATEGORIES.get(categorie, {}).get("fr") or categorie or "boutique"]
    out = []
    def ajoute(q):
        if q not in out:
            out.append(q)
    # les 3 premières : un synonyme par terme de preuve, comme demandé
    for k, terme in enumerate(TERMES_PREUVE_FR[:3]):
        ajoute(f'{syn[k % len(syn)]} "{nom}" "{terme}"')
    # locales
    for modele in LOCALES_FR.get(categorie, []):
        ajoute(modele.format(nom=nom))
    # le reste : autres synonymes x autres termes
    for t in TERMES_PREUVE_FR:
        for sy in syn:
            ajoute(f'{sy} "{nom}" "{t}"')
    return [{"q": q, "langue": "fr"} for q in out[:maximum]]


def domaine(h):
    return ".".join((h or "").split(".")[-2:])


def propre(u):
    """Adresse sans paramètres de suivi (srsltid, utm...)."""
    if not u:
        return ""
    p = urllib.parse.urlparse(u)
    q = [kv for kv in urllib.parse.parse_qsl(p.query) if not re.match(r"(srsltid|utm_|gclid|fbclid)", kv[0], re.I)]
    return urllib.parse.urlunparse(p._replace(query=urllib.parse.urlencode(q), fragment=""))


TERMES_FORTS = re.compile(r"outillage|quincaillerie|[ée]lectroportatif|bricolage|power tools?|werkzeug|herramientas", re.I)
NON_BOUTIQUE = re.compile(r"r[eé]exp[eé]dition|package forwarding|forwarding|colis (?:antilles|dom)|assembl[eé]e nationale|avis (?:clients?|v[eé]rifi)|s[eé]nat\b|minist[eè]re", re.I)
ANNUAIRE = re.compile(r"annuaire|pages? jaunes|r[eé]pertoire d.entreprises", re.I)


def pertinent(categorie, titre, extrait, hote_site, nom, texte_accueil):
    """Le site vend-il de l'outillage ? Un terme fort (quincaillerie, outillage…) dans son titre ou sa
    description suffit ; sinon il faut au moins 2 termes distincts dans le texte. Annuaires écartés."""
    if HOTES_ECARTES.search(hote_site or ""):
        return False
    if categorie != "Outillage":
        return True
    entete = " ".join(t or "" for t in (titre, nom, extrait, hote_site))
    if ANNUAIRE.search(" ".join(t or "" for t in (titre, nom))):
        return False
    if TERMES_FORTS.search(entete):
        return True
    texte = " ".join(t or "" for t in (entete, texte_accueil))
    return len({m.group(0).lower() for m in TERMES_OUTILLAGE.finditer(texte)}) >= 2


def essai_lot(tid, categorie, cle_serpapi, annuaire=None, recherche=serpapi_recherche, verifie=verifie_site,
              langues=("fr", "en"), max_requetes=4, max_candidats=MAX_CANDIDATS, ciblees=False, rejoue=None):
    """Rend (lignes, ecartes, notes). N'écrit rien nulle part."""
    notes, trouves = [], {}
    reqs = requetes_ciblees(tid, categorie, max_requetes) if ciblees else requetes(tid, categorie, list(langues), maximum=max_requetes)
    nb = 0
    bilan = []
    if rejoue is not None:                       # adresses déjà trouvées : aucune requête SerpApi
        reqs = []
        for x in rejoue:
            trouves[x["hote"]] = (x["site"], x.get("url") or x["site"], x.get("requete") or "", x.get("titre"), x.get("extrait"))
    for r in reqs:
        try:
            liste = recherche(r["q"], cle_serpapi)
        except ErreurRecherche as e:
            notes.append(f"{r['q']} → {e.message}")
            if e.genre in ("cle_absente", "quota"):
                break
            continue
        nb += 1
        nouveaux = 0
        for x in liste:
            h = hote(x["url"])
            if h and not HOTES_ECARTES.search(h) and h not in trouves:
                trouves[h] = (site_de(x["url"]), x["url"], r["q"], x.get("titre"), x.get("extrait"))
                nouveaux += 1
        bilan.append({"q": r["q"], "resultats": len(liste), "nouveaux": nouveaux, "sites": []})
    essai_lot.derniers = dict(trouves)
    notes.insert(0, (f"Rejeu : {len(trouves)} adresses lues depuis le fichier, 0 requête SerpApi." if rejoue is not None
                     else f"{nb}/{len(reqs)} requêtes SerpApi réussies ; {len(trouves)} sites distincts trouvés."))
    lignes, ecartes = [], []
    if not trouves:
        return lignes, ecartes, notes, bilan
    boutiques, livraisons = annuaire if annuaire is not None else lit_annuaire()
    connues = {hote(b["url"]): b for b in boutiques}
    par_domaine = {domaine(h): b for h, b in connues.items()}
    livres = {}
    for l in livraisons:
        livres.setdefault(l["boutique_id"], {})[l["territoire_id"]] = l["statut"]
    for h, (u_site, u_serp, q, titre, extrait) in list(trouves.items())[:max_candidats]:
        try:
            rap = verifie(u_site, u_serp, tid)
        except Exception as e:
            lignes.append({"hote": h, "nom": "", "annuaire": "?", "statut": "erreur de lecture", "preuve": "", "extrait": "", "origine": "",
                           "restrictions": type(e).__name__, "requete": q})
            continue
        if not pertinent(categorie, titre, extrait, h, rap.get("nom"), rap.get("texte_accueil")):
            ecartes.append({"hote": h, "nom": rap.get("nom") or titre or "", "requete": q})
            continue
        d = rap["destinations"].get(tid) or {"statut": "aucune_preuve", "preuve_url": None, "restrictions": []}
        b = connues.get(h) or par_domaine.get(domaine(h))
        if b:
            etat_base = livres.get(b["id"], {}).get(tid, "absent pour ce territoire")
            annu = f"oui : {b['nom']} (id {b['id']}, base : {etat_base})"
        else:
            annu = "NON — absente"
        origine = rap.get("expedition_depuis") or ""
        lignes.append({"hote": h, "nom": rap.get("nom") or "", "annuaire": annu, "statut": d["statut"], "origine": origine,
                       "preuve": propre(d.get("preuve_url")), "extrait": (d.get("extrait") or "")[:200], "restrictions": " ; ".join(d.get("restrictions") or []),
                       "alertes": " ; ".join(d.get("alertes") or []), "requete": q})
    for b in bilan:
        b["sites"] = [l["hote"] for l in lignes if l["requete"] == b["q"]]
        b["confirmes"] = [l["hote"] for l in lignes if l["requete"] == b["q"] and l["statut"] == "confirme"]
    return lignes, ecartes, notes, bilan


def temoin(url, tid, verifie=verifie_site):
    """Contrôle du robot sur une page fournie par l'utilisateur (ne compte pas comme une découverte)."""
    rap = verifie(site_de(url), url, tid)
    d = rap["destinations"].get(tid) or {"statut": "aucune_preuve", "preuve_url": None, "extrait": None, "restrictions": []}
    return rap, d


def tableau(lignes, notes, tid, categorie, ecartes=(), bilan=(), tem=None):
    out = [f"# Essai à blanc — {categorie or 'toutes catégories'} → {NOMS_FR(tid)}", ""]
    out += [f"- {n}" for n in notes] + [""]
    if tem:
        rap, d = tem
        out += ["## Témoin (page fournie, hors découverte)",
                f"- {rap['site']} : {d['statut']} ; preuve : {propre(d.get('preuve_url'))} ; extrait : {_cellule(d.get('extrait'))[:220]} ; "
                f"restrictions : {_cellule(' ; '.join(d.get('restrictions') or [])) or 'aucune'}", ""]
    out.append("## Boutiques pertinentes")
    out.append("| Site | Nom lu | Dans l'annuaire ? | Livre depuis | Livraison | Lien de preuve | Phrase lue | Restrictions |")
    out.append("|---|---|---|---|---|---|---|---|")
    ordre = {"confirme": 0, "a_verifier": 1, "exclu": 2, "aucune_preuve": 3}
    for l in sorted(lignes, key=lambda x: (ordre.get(x["statut"], 4), "absente" not in x["annuaire"])):
        out.append("| " + " | ".join(_cellule(l[k]) for k in ("hote", "nom", "annuaire", "origine", "statut", "preuve", "extrait", "restrictions")) + " |")
    out += ["", f"## Écartés (ne vendent pas d'outillage) : {len(ecartes)}"]
    out += [f"- {e['hote']} — {_cellule(e['nom'])[:70]}" for e in ecartes]
    out += ["", "## Requêtes : sites pertinents trouvés / confirmés"]
    for b in bilan:
        out.append(f"- `{b['q']}` : {b['resultats']} résultats, {len(b['sites'])} pertinents, "
                   f"{len(b.get('confirmes', []))} confirmé(s)" + (" → " + ", ".join(b['sites']) if b['sites'] else ""))
    return "\n".join(out)


# ---- Lot « tous les secteurs » : recherches générales, puis requêtes adaptées aux secteurs peu couverts ----
SECTEURS = [   # (nom, détecteur, terme de recherche)
    ("Mode & Vêtements", r"v[eê]tement|pr[eê]t.?[aà].?porter|chaussure|\bmode\b|fashion|maillot", "vêtements"),
    ("Informatique & High-tech", r"informatique|ordinateur|smartphone|high.?tech|[eé]lectronique|t[eé]l[eé]phon|tablette", "informatique high-tech"),
    ("Maison & Déco", r"meuble|d[eé]coration|literie|[eé]lectrom[eé]nager|\bd[eé]co\b|maison", "meubles décoration"),
    ("Bricolage & Outillage", r"quincaillerie|outillage|bricolage|[eé]lectroportatif", "outillage bricolage"),
    ("Auto & Moto", r"pi[eè]ces? auto|pi[eè]ces? moto|automobile|\bmoto\b|pneu|scooter", "pièces auto moto"),
    ("Beauté & Santé", r"cosm[eé]tique|parfum|beaut[eé]|parapharmacie|soin|maquillage", "cosmétique parfum"),
    ("Sport & Loisirs", r"\bsport|fitness|randonn[eé]e|v[eé]lo|plong[eé]e|p[eê]che|loisir", "articles de sport"),
    ("Jouets & Enfants", r"jouet|pu[eé]riculture|b[eé]b[eé]|enfant", "jouets puériculture"),
    ("Alimentation & Boissons", r"[eé]picerie|alimentaire|\bvin\b|rhum|caf[eé]|th[eé]|chocolat|boisson|produits? du terroir", "épicerie rhum produits locaux"),
    ("Animaux", r"animalerie|animaux|chien|chat\b|aquarium", "animalerie"),
    ("Jardin & Piscine", r"jardin|piscine|plante|semence|barbecue", "jardin piscine"),
    ("Livres, Jeux & Culture", r"librairie|livres?\b|jeux? vid[eé]o|musique|bande dessin|papeterie", "livres jeux vidéo"),
    ("Bijoux & Accessoires", r"bijou|montre|accessoire|maroquinerie|sac [aà] main", "bijoux accessoires"),
    ("Cadeaux & Fleurs", r"cadeau|fleur|bouquet|artisanat", "cadeaux artisanat"),
    ("Nautique", r"nautique|bateau|voilier|plaisance|accastillage|kayak|paddle|jet.?ski|\bsurf\b|moteur hors.?bord|semi.?rigide|gilet de sauvetage", "accastillage nautique bateau"),
    ("Énergie solaire & Équipement pro", r"solaire|photovolta|panneau|onduleur|batterie|[eé]quipement professionnel|mat[eé]riel pro", "solaire équipement professionnel"),
]
GENERALES_FR = ['"{nom}" "frais de livraison"', 'boutique en ligne "livraison en {nom}"',
                '"nous livrons en {nom}" "conditions de livraison"', 'livraison "DOM-TOM" "{nom}" boutique']


def secteur_de(*textes):
    """Secteur probable d'après le titre, la description et le texte d'accueil ; « Généraliste / non déterminé » sinon."""
    t = plat(" ".join(x or "" for x in textes))
    meilleur, n = None, 0
    for nom, rx, _ in SECTEURS:
        k = len(re.findall(plat(rx), t))
        if k > n:
            meilleur, n = nom, k
    return meilleur or "Généraliste / non déterminé"


def requetes_secteurs_peu_couverts(tid, trouves, restantes):
    """Après les recherches générales : les secteurs où l'on a le moins de sites (titre + description des résultats)."""
    nom = NOMS[tid]["fr"][0]
    compte = {n: 0 for n, _, _ in SECTEURS}
    for h, v in trouves.items():
        sec = secteur_de(v[3], v[4], h)
        if sec in compte:
            compte[sec] += 1
    ordre = sorted(SECTEURS, key=lambda x: (compte[x[0]], SECTEURS.index(x)))
    return [{"q": f'{terme} "{nom}" "frais de livraison"', "secteur": n, "couverts": compte[n]} for n, _, terme in ordre[:restantes]], compte


DECISIONS = {   # (hôte, territoire) -> décision de Romain (10/12/2026) ; prime sur la lecture automatique
    ("berdoues.com", 0): "ecarte", ("equivalenza.fr", 0): "ecarte",
    ("domiacaraibe.fr", 0): "a_verifier", ("nabillabeauty.com", 0): "a_verifier",
}


def essai_secteurs(tid, cle_serpapi, annuaire=None, recherche=serpapi_recherche, verifie=verifie_site,
                   max_requetes=12, nb_generales=4, max_candidats=40, rejoue=None):
    """Un lot « tous les secteurs » en lecture seule : générales d'abord, puis requêtes adaptées. Rend (lignes, ecartes, notes, bilan)."""
    nom = NOMS[tid]["fr"][0]
    notes, trouves, bilan, nb = [], {}, [], 0

    def lance(r, phase):
        nonlocal nb
        try:
            liste = recherche(r["q"], cle_serpapi)
        except ErreurRecherche as e:
            notes.append(f"{r['q']} → {e.message}")
            return e.genre not in ("cle_absente", "quota")
        nb += 1
        nouveaux = 0
        for x in liste:
            h = hote(x["url"])
            if h and not HOTES_ECARTES.search(h) and h not in trouves:
                trouves[h] = (site_de(x["url"]), x["url"], r["q"], x.get("titre"), x.get("extrait"))
                nouveaux += 1
        bilan.append({"q": r["q"], "phase": phase, "secteur": r.get("secteur", ""), "resultats": len(liste), "nouveaux": nouveaux, "sites": []})
        return True

    suite = True
    if rejoue is not None:                        # adresses déjà trouvées : aucune requête SerpApi
        suite = False
        for x in rejoue:
            trouves[x["hote"]] = (x["site"], x.get("url") or x["site"], x.get("requete") or "", x.get("titre"), x.get("extrait"))
    for modele in ([] if rejoue is not None else GENERALES_FR[:nb_generales]):
        if not lance({"q": modele.format(nom=nom)}, "générale"):
            suite = False
            break
    adaptees, compte = ([], {})
    if suite:
        adaptees, compte = requetes_secteurs_peu_couverts(tid, trouves, max_requetes - len(bilan))
        for r in adaptees:
            if not lance(r, "adaptée"):
                break
    essai_lot.derniers = dict(trouves)
    notes.insert(0, (f"Rejeu : {len(trouves)} adresses lues depuis le fichier, 0 requête SerpApi." if rejoue is not None else
                     f"{nb} requêtes SerpApi réussies ({sum(1 for b in bilan if b['phase'] == 'générale')} générales + "
                     f"{sum(1 for b in bilan if b['phase'] == 'adaptée')} adaptées) ; {len(trouves)} sites distincts trouvés."))
    if compte:
        notes.append("Couverture des secteurs après les recherches générales : " +
                     ", ".join(f"{n} {c}" for n, c in sorted(compte.items(), key=lambda x: x[1])))
    lignes, ecartes = [], []
    if not trouves:
        return lignes, ecartes, notes, bilan
    boutiques, livraisons = annuaire if annuaire is not None else lit_annuaire()
    connues = {hote(b["url"]): b for b in boutiques}
    par_domaine = {domaine(h): b for h, b in connues.items()}
    deja = [h for h in trouves if h in connues or domaine(h) in par_domaine]
    if deja:
        notes.append(f"Déjà dans l'annuaire, non relues ({len(deja)}) : " + ", ".join(deja))
    for h, (u_site, u_serp, q, titre, extrait) in [x for x in trouves.items() if x[0] not in deja][:max_candidats]:
        try:
            rap = verifie(u_site, u_serp, tid)
        except Exception as e:
            lignes.append({"hote": h, "nom": "", "secteur": "", "annuaire": "?", "statut": "erreur de lecture", "preuve": "", "extrait": "",
                           "origine": "", "restrictions": type(e).__name__, "alertes": "", "requete": q})
            continue
        if ANNUAIRE.search(" ".join(t or "" for t in (titre, rap.get("nom")))) or NON_BOUTIQUE.search(" ".join(t or "" for t in (titre, rap.get("nom"), h))):
            ecartes.append({"hote": h, "nom": rap.get("nom") or titre or "", "requete": q})
            continue
        d = dict(rap["destinations"].get(tid) or {"statut": "aucune_preuve", "preuve_url": None, "restrictions": [], "alertes": []})
        decision = DECISIONS.get((h, tid))
        if decision == "ecarte":
            ecartes.append({"hote": h, "nom": (rap.get("nom") or titre or "") + " — écartée pour ce territoire (décision de Romain)", "requete": q})
            continue
        if decision == "a_verifier" and d.get("statut") == "confirme":
            d["statut"] = "a_verifier"
            d["alertes"] = list(d.get("alertes") or []) + ["gardée à vérifier (décision de Romain)"]
        lignes.append({"hote": h, "nom": rap.get("nom") or "", "secteur": secteur_de(titre, extrait, rap.get("nom"), (rap.get("texte_accueil") or "")[:1500]),
                       "annuaire": "NON — absente", "statut": d["statut"], "origine": rap.get("expedition_depuis") or "",
                       "preuve": propre(d.get("preuve_url")), "extrait": (d.get("extrait") or "")[:200],
                       "restrictions": " ; ".join(d.get("restrictions") or []), "alertes": " ; ".join(d.get("alertes") or []), "requete": q})
    for b in bilan:
        b["sites"] = [l["hote"] for l in lignes if l["requete"] == b["q"]]
        b["confirmes"] = [l["hote"] for l in lignes if l["requete"] == b["q"] and l["statut"] == "confirme"]
    return lignes, ecartes, notes, bilan


def tableau_secteurs(lignes, notes, tid, ecartes=(), bilan=()):
    out = [f"# Essai à blanc — Tous les secteurs → {NOMS_FR(tid)}", ""]
    out += [f"- {n}" for n in notes] + [""]
    out.append("## Nouvelles boutiques (absentes de l'annuaire)")
    out.append("| Site | Nom lu | Secteur | Livre depuis | Livraison | Lien de preuve | Phrase lue | Restrictions |")
    out.append("|---|---|---|---|---|---|---|---|")
    ordre = {"confirme": 0, "a_verifier": 1, "exclu": 2, "aucune_preuve": 3}
    for l in sorted(lignes, key=lambda x: (ordre.get(x["statut"], 4), x["secteur"])):
        out.append("| " + " | ".join(_cellule(l[k]) for k in ("hote", "nom", "secteur", "origine", "statut", "preuve", "extrait", "restrictions")) + " |")
    out += ["", f"## Écartés (annuaires, pas des boutiques) : {len(ecartes)}"]
    out += [f"- {e['hote']} — {_cellule(e['nom'])[:70]}" for e in ecartes]
    out += ["", "## Requêtes"]
    for b in bilan:
        out.append(f"- [{b['phase']}{' · ' + b['secteur'] if b['secteur'] else ''}] `{b['q']}` : {b['resultats']} résultats, "
                   f"{b['nouveaux']} nouveaux sites, {len(b.get('confirmes', []))} confirmé(s)")
    return "\n".join(out)


# ---- Passage automatique (planifié) : rotation territoires × secteurs, plafond dur de requêtes, rapport unique ----
# Lecture seule : rien n'est écrit dans la base. Le seul effet de bord est la notification (ticket GitHub) quand un lot
# contient des propositions ; la mise en ligne reste soumise à la validation de Romain.
MAX_REQUETES_PASSAGE = 6          # plafond dur d'un passage (plan gratuit SerpApi : 100 recherches / mois)
REQUETES_PAR_TERRITOIRE = 3
MAX_CANDIDATS_PASSAGE = 30
SANS_SECTEUR = {"Généraliste"}
# Terme de recherche par catégorie de l'annuaire. Une catégorie absente de cette liste (nouvelle catégorie ajoutée
# plus tard à l'annuaire) est cherchée sous son propre nom : elle est donc prise en compte sans modifier le robot.
TERMES_SECTEUR = {
    "Auto": "pièces auto", "Moto": "pièces moto", "Pièces": "pièces détachées", "Pneus": "pneus",
    "Beauté": "cosmétique parfum", "Santé": "parapharmacie", "Informatique": "informatique",
    "Téléphonie": "téléphonie accessoires", "Électronique": "électronique", "Électricité": "matériel électrique",
    "Électroménager": "électroménager", "Jardin": "jardin piscine", "Jouets & Enfants": "jouets puériculture",
    "Loisirs": "loisirs créatifs", "Mobilité": "trottinette vélo électrique", "Mode & Vêtements": "vêtements",
    "Modélisme": "modélisme", "Nautique": "accastillage nautique bateau", "Outillage": "outillage bricolage", "Sport": "articles de sport",
}


def couverture(boutiques, livraisons):
    """{territoire: {"total": livraisons confirmées, "par": {catégorie: nombre}}} d'après l'annuaire."""
    cats = {b["id"]: (b.get("categories") or []) for b in boutiques}
    out = {tid: {"total": 0, "par": {}} for tid in NOMS}
    for l in livraisons:
        if l.get("statut") != "confirme" or l.get("territoire_id") not in out:
            continue
        o = out[l["territoire_id"]]
        o["total"] += 1
        for c in cats.get(l["boutique_id"], []):
            o["par"][c] = o["par"].get(c, 0) + 1
    return out


def choisir_territoires(cov, derniers=None, nb=2):
    """Rotation : les territoires passés le moins récemment d'abord (jamais passés = en tête), puis les moins fournis.
    Sur 11 territoires et 2 par passage, tous sont couverts en 6 passages."""
    derniers = derniers or {}
    return [t for t in sorted(NOMS, key=lambda t: (derniers.get(t, ""), cov[t]["total"], t))][:nb]


def secteurs_peu_fournis(cov_territoire, categories, nb=REQUETES_PAR_TERRITOIRE, deja=None):
    """Les nb catégories les moins fournies pour ce territoire, en laissant de côté celles déjà cherchées (`deja` : {catégorie: nombre de fois}).
    Les catégories de l'annuaire (y compris les nouvelles) et celles du robot sont toutes candidates."""
    deja = deja or {}
    noms = (set(categories) | set(TERMES_SECTEUR)) - SANS_SECTEUR
    ordre = sorted(noms, key=lambda c: (deja.get(c, 0), cov_territoire["par"].get(c, 0), c))
    return [(c, TERMES_SECTEUR.get(c) or c.lower()) for c in ordre[:nb]]


class Budget:
    """Plafond dur : au-delà, la requête n'est pas lancée. Une requête est comptée dès qu'elle est tentée."""
    def __init__(self, maximum=MAX_REQUETES_PASSAGE):
        self.maximum = min(int(maximum), MAX_REQUETES_PASSAGE)
        self.utilisees = 0

    def enveloppe(self, recherche):
        def f(q, cle):
            if self.utilisees >= self.maximum:
                raise ErreurRecherche("budget", f"Plafond de {self.maximum} requêtes atteint : requête non lancée.")
            self.utilisees += 1
            return recherche(q, cle)
        return f



PAYS_RECHERCHE = {   # code -> (nom, langue, paramètres Google, modèle de requête) ; passage « pays » : boutiques étrangères qui livrent les territoires
    "us": ("États-Unis", "en", {"gl": "us", "hl": "en"}, '"add to cart" "ships to" "{n}" -parcel -courier -forwarding -"shipping calculator"'),
    "de": ("Allemagne", "de", {"gl": "de", "hl": "de"}, '"in den Warenkorb" "Versand nach" "{n}" -paket -spedition -versandrechner'),
    "gb": ("Royaume-Uni", "en", {"gl": "uk", "hl": "en"}, '"add to basket" "delivery to" "{n}" -parcel -courier -forwarding'),
    "be": ("Belgique", "fr", {"gl": "be", "hl": "fr"}, '"ajouter au panier" "livraison" "{n}" -colis -transporteur -relais -"suivi de colis"'),
    "ch": ("Suisse", "fr", {"gl": "ch", "hl": "fr"}, '"ajouter au panier" "livraison" "{n}" -colis -transporteur -relais -"suivi de colis"'),
    "ca": ("Canada", "fr", {"gl": "ca", "hl": "fr"}, '"ajouter au panier" "livraison" "{n}" -colis -transporteur -relais -"suivi de colis"'),
    "lu": ("Luxembourg", "fr", {"gl": "lu", "hl": "fr"}, '"ajouter au panier" "livraison" "{n}" -colis -transporteur -relais -"suivi de colis"'),
}
TERRITOIRES_PAYS = {"us": [0, 3], "de": [1, 2], "gb": [1, 4], "be": [0, 3], "ch": [1, 3], "ca": [0], "lu": [1]}   # deux territoires par pays, une requête chacun


def plan_pays(codes):
    """[{territoire, secteur, q, extra}] : une requête par (pays, territoire), dans la langue du pays. Aucune requête lancée ici."""
    plan = []
    for c in codes:
        if c not in PAYS_RECHERCHE:
            continue
        nom, lg, extra, modele = PAYS_RECHERCHE[c]
        for tid in TERRITOIRES_PAYS[c]:
            n = (NOMS[tid].get(lg) or NOMS[tid]["fr"])[0]
            plan.append({"territoire": tid, "secteur": f"Pays : {nom}", "q": modele.format(n=n), "extra": extra, "couverts": 0})
    return plan


def compte_serpapi(cle, session=requests):
    """Recherches restantes sur le compte (point d'accès « account » : ne consomme aucune recherche)."""
    try:
        r = session.get("https://serpapi.com/account", params={"api_key": cle}, timeout=30)
        d = r.json()
        return {"restantes": d.get("total_searches_left"), "ce_mois": d.get("this_month_usage"), "plan": d.get("searches_per_month")}
    except Exception:
        return None


DELAI_SITE = 90        # secondes accordées à la lecture d'un site (page d'accueil, livraison, CGV, catalogue) ; au-delà : on passe au suivant
DELAI_TOTAL = 600      # secondes pour l'ensemble des lectures du passage ; au-delà : les sites restants sont notés « non lus »

TRANSPORTEUR = re.compile(
    r"livraison de colis|envoi de colis|exp[eé]dition de colis|transport de colis|transitaire|fret\b|d[eé]m[eé]nagement|"
    r"courrier express|messagerie express|r[eé]exp[eé]dition|freight forward|parcel (?:delivery|forwarding)|package forwarding|"
    r"conteneurs?\b|transport maritime", re.I)
PANIER = re.compile(r"ajouter au panier|add to cart|mon panier|votre panier|panier \(|\bcart\b|acheter", re.I)
BLOG = re.compile(r"/blog/|/actualit|/news/|/article|/\d{4}/\d{2}/", re.I)


def avec_delai(fonction, secondes, *args):
    """Lance la fonction dans un fil à part. Rend ("ok", valeur), ("erreur", exception) ou ("delai", None).
    Un site trop lent est abandonné : le fil reste en arrière-plan (démon), il ne bloque ni le passage ni sa sortie."""
    boite = {}

    def cible():
        try:
            boite["v"] = ("ok", fonction(*args))
        except Exception as e:                     # noqa: BLE001 — jamais bloquant
            boite["v"] = ("erreur", e)
    t = threading.Thread(target=cible, daemon=True)
    t.start()
    t.join(max(0.0, secondes))
    return boite.get("v", ("delai", None))


# Négations que la lecture de base laisse passer quand un adverbe s'intercale (« Nous ne livrons actuellement pas dans les DOM-TOM »)
NEGATION_LARGE = re.compile(
    r"\bne\s+(?:\w+\s+){0,3}?(?:livr|exp[eé]di|desserv|propos|assur)\w*\s+(?:\w+\s+){0,3}?pas\b|pas de livraison|aucune livraison|"
    r"\bnot\s+(?:\w+\s+){0,2}?(?:ship|deliver)|n.?est pas (?:possible|disponible|assur)|(?:hors|sauf|except\w*|exclu\w*)\b[^.]{0,40}(?:dom|outre|territoire)", re.I)


def mention_territoire_valide(extrait, tid):
    """Vrai si la phrase NOMME le territoire comme tel : pas un nom de commune (« Montbonnot-Saint-Martin »,
    « Saint-Martin-de-Crau »), pas une adresse (code postal métropolitain, « Cedex »)."""
    p = plat(extrait)
    for m in MOTIFS[tid].finditer(p):
        if p[max(0, m.start() - 1):m.start()] == "-":
            continue                                     # collé à un autre nom par un trait d'union : commune ou lieu-dit
        if re.match(r"-(?!et-|\()\w", p[m.end():m.end() + 6]):
            continue
        zone = p[max(0, m.start() - 14):m.end() + 14]
        if re.search(r"cedex|\b(?!97|98)\d{5}\b", zone):
            continue                                     # adresse postale en France métropolitaine
        return True
    return False


def categorie_depuis(textes, source):
    """(secteur, source) d'après des textes de CATALOGUE (titres, types de produits) ou, à défaut, de la page d'accueil.
    En cas de doute : (None, raison) — la catégorie reste « à vérifier »."""
    t = plat(" ".join(x or "" for x in textes))
    t = re.sub(r"\b(?:the|chat|cafe racer)\b", " ", t)       # « the » anglais ≠ thé ; « café racer » ≠ café
    note = sorted(((len(re.findall(plat(rx), t)), nom) for nom, rx, _ in SECTEURS), reverse=True)
    (n1, s1), (n2, _) = note[0], note[1]
    mini = 3 if source == "catalogue" else 4
    if n1 >= mini and n1 >= 2 * max(n2, 1):
        return s1, source
    return None, ("catalogue illisible ou partagé entre plusieurs secteurs" if n1 else "aucun indice de secteur")


def lit_catalogue(url_site, SiteClasse=Site):
    """Titres, types et étiquettes des premiers produits (Shopify /products.json, WooCommerce API) ; [] si le flux n'existe pas."""
    base = site_de(url_site)
    site = SiteClasse(base)
    for chemin in ("/products.json?limit=60", "/wp-json/wc/store/v1/products?per_page=60"):
        etat, data = site.get(base + chemin, json_attendu=True)
        if etat != "ok" or not data:
            continue
        produits = data.get("products") if isinstance(data, dict) else data
        out = []
        for p in produits or []:
            if isinstance(p, dict):
                out += [str(p.get("title") or p.get("name") or ""), str(p.get("product_type") or "")]
                tags = p.get("tags") or []
                out += [str(x) for x in (tags if isinstance(tags, list) else str(tags).split(","))]
                out += [str(c.get("name", "")) for c in (p.get("categories") or []) if isinstance(c, dict)]
        if any(out):
            return out
    return []


def verifie_strict(url_site, url_serp, tid):
    """Lecture du passage automatique : une extension de pays (.nc, .re…) ou un « à Mayotte » dans le titre ne déduisent JAMAIS une destination."""
    return verifie_site(url_site, url_serp, tid, deduire_local=False)


AFFIRME = re.compile(
    r"nous livrons|livr\w+\s+(?:vers|en|au|aux|dans|a)\b|expedi\w+\s+(?:vers|en|au|aux|dans|a)\b|ship(?:s|ping)? to|deliver\w* to|"
    r"\d+(?:[.,]\d+)?\s?(?:€|eur\b|euros?)")
GRATUITE = re.compile(r"gratuit|offert|free (?:shipping|delivery)")
EXCEPTION = re.compile(r"ne s.applique pas|n.est pas (?:applicable|valable|propos)|sauf|except|\bhors\b|exclu|not (?:apply|valid|available)|ne concerne pas")


def position_phrase(page_plat, phrase_plat):
    """Indice de la phrase dans la page, en ignorant espaces, sauts de ligne et ponctuation (le texte relu n'a pas la même mise en forme)."""
    cp, ip = [], []
    for i, c in enumerate(page_plat):
        if c.isalnum():
            cp.append(c)
            ip.append(i)
    cible = "".join(c for c in phrase_plat if c.isalnum())[:60]
    k = "".join(cp).find(cible) if cible else -1
    return ip[k] if k >= 0 else -1


def exception_avant(avant_plat, extrait):
    """Même jugement que exception_gratuite, sur le contexte (500 caractères avant la phrase) lu avec la phrase elle-même."""
    return bool(avant_plat) and not AFFIRME.search(plat(extrait or "")) and bool(GRATUITE.search(avant_plat) and EXCEPTION.search(avant_plat))


def exception_gratuite(texte_page, extrait):
    """Vrai si la phrase n'est qu'un élément d'une exception à la gratuité (« La livraison gratuite ne s'applique pas à : DOM-TOM (…) »)
    et ne dit rien d'affirmatif sur la livraison elle-même."""
    page, ph = plat(texte_page or ""), plat(extrait or "")
    i = position_phrase(page, ph) if ph else -1
    if i < 0 or AFFIRME.search(ph):
        return False
    avant = page[max(0, i - 500):i]
    return bool(GRATUITE.search(avant) and EXCEPTION.search(avant))


def lit_page_texte(url, SiteClasse=Site):
    """Texte de la page de preuve (pour juger le contexte d'une phrase) ; '' si illisible."""
    site = SiteClasse(site_de(url))
    etat, html = site.get(url)
    return BeautifulSoup(html, "html.parser").get_text("\n") if etat == "ok" and html else ""


def _resume(dest):
    return {tid: {"statut": d["statut"], "preuve": propre(d.get("preuve_url")), "extrait": (d.get("extrait") or "")[:400],
                  "lu_le": d.get("verifie_le") or date.today().isoformat(), "contexte_lu": d.get("contexte_lu"), "contexte_avant": d.get("contexte_avant"),
                  "restrictions": list(d.get("restrictions") or []), "alertes": list(d.get("alertes") or [])}
            for tid, d in dest.items() if d.get("statut") in ("confirme", "a_verifier")}


def passage_auto(territoires, cle_serpapi, annuaire=None, recherche=serpapi_recherche, verifie=verifie_strict,
                 budget=None, par_territoire=REQUETES_PAR_TERRITOIRE, catalogue=lit_catalogue, contexte=lit_page_texte, historique=None,
                 delai_site=DELAI_SITE, delai_total=DELAI_TOTAL, rejoue=None, requetes_pays=None):
    """Un passage : pour chaque territoire, ses secteurs les moins fournis ; vérification des sites nouveaux ;
    doublons, transporteurs et non-boutiques écartés ; preuves ambiguës laissées « à vérifier ».
    `rejoue` = liste d'adresses déjà trouvées [{url, titre, extrait, territoires}] : aucune requête SerpApi.
    Rend un dictionnaire (le rapport)."""
    budget = budget or Budget()
    lance = budget.enveloppe(recherche)
    boutiques, livraisons = annuaire if annuaire is not None else lit_annuaire()
    cov = couverture(boutiques, livraisons)
    categories = {c for b in boutiques for c in (b.get("categories") or [])}
    notes, bilan, trouves, plan = [], [], {}, []
    arret = False

    def ajoute(url, titre, extrait, tid, q):
        h = hote(url)
        if h and not HOTES_ECARTES.search(h):
            nouveau = h not in trouves
            if nouveau:
                trouves[h] = {"site": site_de(url), "url": url, "titre": titre, "extrait": extrait, "requetes": [], "territoires": set()}
            trouves[h]["requetes"].append(q)
            trouves[h]["territoires"].add(tid)
            return nouveau
        return False

    if rejoue is not None:
        for x in rejoue:
            for tid in x.get("territoires") or [territoires[0]]:
                ajoute(x["url"], x.get("titre"), x.get("extrait"), tid, "(rejeu)")
        notes.append(f"Rejeu : {len(trouves)} adresses lues dans le fichier, 0 requête SerpApi.")
    elif requetes_pays:
        for item in requetes_pays:
            plan.append({k: item[k] for k in ("territoire", "secteur", "q", "couverts")})
            if arret:
                continue
            extra = item.get("extra") or {}
            try:
                liste = budget.enveloppe(lambda q, c, e=extra: recherche(q, c, **e) if e else recherche(q, c))(item["q"], cle_serpapi)
            except ErreurRecherche as e:
                notes.append(f"{item['q']} → {e.message}")
                if e.genre in ("cle_absente", "quota", "budget"):
                    arret = True
                continue
            nouveaux = sum(1 for x in liste if ajoute(x["url"], x.get("titre"), x.get("extrait"), item["territoire"], item["q"]))
            bilan.append({"q": item["q"], "territoire": item["territoire"], "secteur": item["secteur"], "resultats": len(liste), "nouveaux": nouveaux})
    else:
        for tid in territoires:
            nom = NOMS[tid]["fr"][0]
            for cat, terme in secteurs_peu_fournis(cov[tid], categories, par_territoire, (historique or {}).get(tid)):
                q = f'{terme} "{nom}" "frais de livraison"'
                plan.append({"territoire": tid, "secteur": cat, "q": q, "couverts": cov[tid]["par"].get(cat, 0)})
                if arret:
                    continue
                try:
                    liste = lance(q, cle_serpapi)
                except ErreurRecherche as e:
                    notes.append(f"{q} → {e.message}")
                    if e.genre in ("cle_absente", "quota", "budget"):
                        arret = True
                    continue
                nouveaux = sum(1 for x in liste if ajoute(x["url"], x.get("titre"), x.get("extrait"), tid, q))
                bilan.append({"q": q, "territoire": tid, "secteur": cat, "resultats": len(liste), "nouveaux": nouveaux})
    connues = {hote(b["url"]): b for b in boutiques}
    par_domaine = {domaine(h): b for h, b in connues.items()}
    doublons = [{"hote": h, "annuaire": (connues.get(h) or par_domaine[domaine(h)])["nom"]}
                for h in trouves if h in connues or domaine(h) in par_domaine]
    deja = {d["hote"] for d in doublons}
    propositions, a_verifier, sans_preuve, ecartes, non_lus, controle, autres = [], [], [], [], [], [], []
    debut = time.time()
    for h, v in [x for x in trouves.items() if x[0] not in deja][:MAX_CANDIDATS_PASSAGE]:
        reste = delai_total - (time.time() - debut)
        if reste <= 0:
            non_lus.append({"hote": h, "raison": f"non lu : délai total de {delai_total} s atteint"})
            continue
        tid0 = sorted(v["territoires"])[0]

        def lire(site=v["site"], url=v["url"], t0=tid0):
            rap = verifie(site, url, t0)
            texte = " ".join(x or "" for x in (v["titre"], rap.get("nom"), (rap.get("texte_accueil") or "")[:1200]))
            if not any(d.get("statut") in ("confirme", "a_verifier") for d in rap["destinations"].values()):
                return rap, None
            if TRANSPORTEUR.search(texte) and not PANIER.search(rap.get("texte_accueil") or ""):
                return rap, None                       # transporteur : inutile de lire un catalogue
            pages = {}
            for t_, d_ in rap["destinations"].items():
                u_ = d_.get("preuve_url")
                if d_.get("statut") == "confirme" and u_ and u_ not in pages and d_.get("contexte_avant") is None:
                    try:
                        pages[u_] = contexte(u_)
                    except Exception:                   # noqa: BLE001
                        pages[u_] = ""
            rap["_pages"] = pages
            try:
                return rap, catalogue(site)
            except Exception:                           # noqa: BLE001
                return rap, []
        etat, val = avec_delai(lire, min(delai_site, reste))
        if etat == "delai":
            non_lus.append({"hote": h, "raison": f"non lu : plus de {int(min(delai_site, reste))} s (site lent), passage au suivant"})
            continue
        if etat == "erreur":
            sans_preuve.append({"hote": h, "nom": "", "raison": "erreur de lecture : " + type(val).__name__})
            continue
        rap, prod = val
        nom_lu = rap.get("nom") or v["titre"] or ""
        if ANNUAIRE.search(" ".join(t or "" for t in (v["titre"], rap.get("nom")))) or NON_BOUTIQUE.search(" ".join(t or "" for t in (v["titre"], rap.get("nom"), h))):
            ecartes.append({"hote": h, "nom": nom_lu, "raison": "annuaire ou non-boutique"})
            continue
        texte_site = " ".join(x or "" for x in (v["titre"], rap.get("nom"), (rap.get("texte_accueil") or "")[:1200]))
        if TRANSPORTEUR.search(texte_site) and not PANIER.search(rap.get("texte_accueil") or "") and not prod:
            ecartes.append({"hote": h, "nom": nom_lu, "raison": "transporteur / réexpéditeur : ne vend pas de produits"})
            continue
        avant, dest, retrogrades = {}, {}, []
        for tid in NOMS:
            d = dict(rap["destinations"].get(tid) or {"statut": "aucune_preuve"})
            if d.get("statut") in ("confirme", "a_verifier"):
                avant[tid] = dict(d)
            decision = DECISIONS.get((h, tid))
            if decision == "ecarte":
                continue
            if decision == "a_verifier" and d.get("statut") == "confirme":
                d["statut"] = "a_verifier"
                d["alertes"] = list(d.get("alertes") or []) + ["gardée à vérifier (décision de Romain)"]
            if d.get("statut") == "confirme":
                if NEGATION_LARGE.search(plat(d.get("extrait") or "")):
                    retrogrades.append((tid, "la phrase exclut la livraison (« ne livrons pas… »)"))
                    continue
                if exception_avant(d.get("contexte_avant"), d.get("extrait") or "") if d.get("contexte_avant") is not None \
                        else exception_gratuite((rap.get("_pages") or {}).get(d.get("preuve_url") or "", ""), d.get("extrait") or ""):
                    d["statut"] = "a_verifier"
                    d["alertes"] = list(d.get("alertes") or []) + ["simple exception à la gratuité de la livraison : livraison non confirmée"]
                    retrogrades.append((tid, "la phrase n'est qu'une exception à la gratuité ; le contexte ne confirme pas la livraison"))
                elif not mention_territoire_valide(d.get("extrait") or "", tid):
                    retrogrades.append((tid, "la phrase ne nomme pas le territoire comme destination (nom de commune ou adresse)"))
                    continue                            # aucune preuve : le territoire n'est pas cité
                u = d.get("preuve_url") or ""
                if domaine(hote(u)) != domaine(h):
                    d["statut"] = "a_verifier"
                    d["alertes"] = list(d.get("alertes") or []) + ["preuve hors du site du marchand"]
                    retrogrades.append((tid, "preuve hors du site du marchand"))
                elif BLOG.search(u):
                    d["statut"] = "a_verifier"
                    d["alertes"] = list(d.get("alertes") or []) + ["la preuve est un article de blog, pas une page de conditions"]
                    retrogrades.append((tid, "preuve = article de blog"))
            if d.get("statut") in ("confirme", "a_verifier"):
                dest[tid] = d
        secteur, src = categorie_depuis(prod, "catalogue") if prod else (None, "pas de catalogue lisible")
        if secteur is None:
            secteur, src2 = categorie_depuis([v["titre"], v["extrait"], rap.get("nom"), (rap.get("texte_accueil") or "")[:1500]], "accueil")
            src = src2 if secteur else src
        categorie = secteur or "À vérifier"
        cherches = set(v["territoires"])                # territoires réellement demandés pour CE site (par requête)
        confirmees = [t for t, d in dest.items() if d["statut"] == "confirme" and t in cherches]
        a_verif_cherches = [t for t, d in dest.items() if t in cherches]
        ailleurs = sorted(t for t, d in dest.items() if t not in cherches)
        if avant or retrogrades:
            controle.append({"hote": h, "nom": nom_lu, "avant": _resume(avant), "apres": _resume(dest),
                             "retrogrades": [{"territoire": t, "motif": m} for t, m in retrogrades]})
        if not dest:
            sans_preuve.append({"hote": h, "nom": nom_lu, "raison": "aucune preuve de livraison vers un territoire"
                                + (" (preuve écartée : " + retrogrades[0][1] + ")" if retrogrades else "")})
            continue
        for t_, d_ in dest.items():
            ca = d_.get("contexte_avant")
            d_["contexte_lu"] = len(ca) if ca else 0
            d_["contexte_avant"] = ca[-200:] if ca else "(contexte non disponible)"
        fiche = {"hote": h, "site": v["site"], "nom": nom_lu, "requetes": v["requetes"], "secteur": categorie,
                 "recherche": sorted(cherches), "ailleurs": ailleurs,
                 "secteur_source": (src if secteur else "doute : " + str(src)),
                 "origine": rap.get("expedition_depuis") or "", "trouvee_pour": sorted(v["territoires"]),
                 "destinations": _resume(dest)}
        if confirmees:
            propositions.append(fiche)
        elif a_verif_cherches:
            a_verifier.append(fiche)
        else:
            autres.append(fiche)                        # livraison vue seulement vers un autre territoire : signalée, jamais comptée
    return {"territoires": list(territoires), "plan": plan, "bilan": bilan, "notes": notes, "requetes_lancees": budget.utilisees,
            "plafond": budget.maximum, "sites_trouves": len(trouves), "doublons": doublons, "ecartes": ecartes,
            "propositions": propositions, "a_verifier": a_verifier, "autres_territoires": autres, "sans_preuve": sans_preuve, "non_lus": non_lus,
            "controle": controle, "delais": {"site": delai_site, "total": delai_total, "duree": round(time.time() - debut, 1)},
            "couverture": {tid: cov[tid]["total"] for tid in NOMS}}


def _dest_txt(d, ids=None):
    return ", ".join(f"{NOMS[t]['fr'][0]}" + ("" if d[t]["statut"] == "confirme" else " (à vérifier)")
                     for t in sorted(d) if ids is None or t in ids)


def rapport_markdown(res, avant=None, apres=None):
    t = [NOMS[x]["fr"][0] for x in res["territoires"]]
    out = [f"# Rapport de découverte — {' + '.join(t)} — {date.today().strftime('%d/%m/%Y')}", "",
           "Lecture seule : rien n'est écrit dans la base, aucune mise en ligne sans validation.", "",
           f"- Requêtes SerpApi lancées : **{res['requetes_lancees']}** (plafond {res['plafond']})."]
    if avant and apres and avant.get("restantes") is not None and apres.get("restantes") is not None:
        out.append(f"- Compte SerpApi : {avant['restantes']} recherches restantes avant, {apres['restantes']} après "
                   f"(consommées : {avant['restantes'] - apres['restantes']}).")
    out += [f"- Sites distincts trouvés : {res['sites_trouves']} ; déjà dans l'annuaire : {len(res['doublons'])} ; "
            f"écartés (annuaires, transporteurs…) : {len(res['ecartes'])} ; non lus (délai) : {len(res.get('non_lus') or [])}.",
            f"- Propositions : **{len(res['propositions'])}** avec preuve, **{len(res['a_verifier'])}** à vérifier."] + [f"- {n}" for n in res["notes"]] + [""]
    out.append("## Secteurs interrogés (les moins fournis de l'annuaire)")
    for p in res["plan"]:
        out.append(f"- {NOMS[p['territoire']]['fr'][0]} · {p['secteur']} ({p['couverts']} confirmée(s) aujourd'hui) : `{p['q']}`")
    out += ["", "## Confirmations par territoire recherché (phrase exacte, URL, date de lecture)"]
    for tid in res["territoires"]:
        out.append(f"### {NOMS[tid]['fr'][0]}")
        n = 0
        for f in res["propositions"]:
            d = f["destinations"].get(tid)
            if d and d["statut"] == "confirme":
                n += 1
                out.append(f"- {f['hote']} — « {_cellule(d['extrait'])} » — {d['preuve']} — lu le {d.get('lu_le', '')} (contexte lu avec la phrase : {d.get('contexte_lu')} car. ; juste avant : « {_cellule(d.get('contexte_avant') or '')} »)")
        if not n:
            out.append("Aucune confirmation.")
    if res.get("autres_territoires") or any(f.get("ailleurs") for f in res["propositions"] + res["a_verifier"]):
        out += ["", "## Livraisons vues vers d'autres territoires (non comptées pour la recherche)"]
        for f in res.get("autres_territoires", []) + [x for x in res["propositions"] + res["a_verifier"] if x.get("ailleurs")]:
            noms = ", ".join(f"{NOMS[t]['fr'][0]} ({f['destinations'][t]['statut']})" for t in f["ailleurs"])
            out.append(f"- {f['hote']} : {noms}")
    for titre, liste in (("Nouvelles boutiques proposées (au moins une destination confirmée)", res["propositions"]),
                         ("Preuves ambiguës : à vérifier", res["a_verifier"])):
        out += ["", f"## {titre}"]
        if not liste:
            out.append("Aucune.")
            continue
        out += ["| Site | Nom lu | Secteur | Livre depuis | Destinations | Lien de preuve | Restrictions |", "|---|---|---|---|---|---|---|"]
        for f in liste:
            preuve = next((d["preuve"] for t_, d in sorted(f["destinations"].items()) if d["statut"] == "confirme"),
                          next(iter(f["destinations"].values()))["preuve"])
            restr = " ; ".join(dict.fromkeys(r for d in f["destinations"].values() for r in d["restrictions"] + d["alertes"]))
            out.append("| " + " | ".join(_cellule(x) for x in (f["hote"], f["nom"], f["secteur"], f["origine"], _dest_txt(f["destinations"]), preuve, restr)) + " |")
    out += ["", f"## Doublons écartés (déjà dans l'annuaire) : {len(res['doublons'])}"]
    out += [f"- {d['hote']} = {_cellule(d['annuaire'])}" for d in res["doublons"]]
    out += ["", f"## Sans preuve ou non-boutiques : {len(res['sans_preuve']) + len(res['ecartes'])}"]
    out += [f"- {x['hote']} — {_cellule(x.get('raison') or 'non-boutique')}" for x in res["sans_preuve"] + res["ecartes"]]
    if res.get("non_lus"):
        out += ["", f"## Sites non lus (délai dépassé) : {len(res['non_lus'])}"] + [f"- {x['hote']} — {x['raison']}" for x in res["non_lus"]]
    if res.get("controle"):
        out += ["", "## Contrôle avant / après (preuves de livraison)"]
        for c in res["controle"]:
            out.append(f"### {c['hote']}")
            for etiquette, cle in (("Avant", "avant"), ("Après", "apres")):
                lignes = [f"{NOMS[t]['fr'][0]} : {d['statut']}" for t, d in sorted(c[cle].items())]
                out.append(f"- {etiquette} : " + (" ; ".join(lignes) if lignes else "aucune destination"))
            for r in c["retrogrades"]:
                out.append(f"- Retirée/rétrogradée : {NOMS[r['territoire']]['fr'][0]} — {r['motif']}")
            for t, d in sorted(c["apres"].items()):
                if d["statut"] == "confirme":
                    out.append(f"- Confirmation conservée {NOMS[t]['fr'][0]} : « {_cellule(d['extrait'])[:150]} » — {d['preuve']}")
    out += ["", "## Requêtes"] + [f"- {NOMS[b['territoire']]['fr'][0]} · {b['secteur']} : {b['resultats']} résultats, {b['nouveaux']} nouveaux sites" for b in res["bilan"]]
    if res.get("delais"):
        out += ["", f"Délais : {res['delais']['site']} s par site, {res['delais']['total']} s au total ; lectures terminées en {res['delais']['duree']} s."]
    return "\n".join(out)


def doit_notifier(res, essai=False):
    """Notification quand le lot contient au moins une proposition avec preuve (une seule par lot). En essai, toujours, pour tester le canal."""
    return bool(res["propositions"]) or essai


def notifie(res, depot, jeton, rapport, session=requests, essai=False, lien_passage=""):
    """Ouvre un ticket GitHub qui mentionne le propriétaire du dépôt : GitHub envoie la notification (e-mail / appli).
    Rend l'URL du ticket, ou None si le lot ne contient rien (hors essai) ou en cas d'échec (jamais bloquant)."""
    if not doit_notifier(res, essai):
        return None
    n, v = len(res["propositions"]), len(res["a_verifier"])
    titre = (f"Découverte : {n} proposition(s) avec preuve, {v} à vérifier ({', '.join(NOMS[t]['fr'][0] for t in res['territoires'])})"
             + ("" if n or v else " — aucune proposition (essai de la notification)"))
    proprietaire = depot.split("/")[0]
    corps = (f"@{proprietaire} un passage de découverte est terminé. Rien n'est en ligne : validation attendue.\n\n"
             f"Requêtes SerpApi lancées : {res['requetes_lancees']}/{res['plafond']}.\n"
             + (f"Passage : {lien_passage}\n" if lien_passage else "") + "\n" + rapport[:50000])
    try:
        r = session.post(f"https://api.github.com/repos/{depot}/issues", json={"title": titre, "body": corps},
                         headers={"Authorization": f"Bearer {jeton}", "Accept": "application/vnd.github+json"}, timeout=30)
        return r.json().get("html_url") if r.status_code < 300 else None
    except Exception:
        return None


# ---- Programme hebdomadaire : mémoire de la rotation, plafonds, bilan ----
PROGRAMME = {"max_passages": 4, "max_requetes": 24, "ecart_mini_jours": 5}
ESSAIS_ANTERIEURS = {   # deux passages réels du 10/12/2026 (Saint-Martin, Nouvelle-Calédonie) : comptés dans la rotation, pas dans le programme
    "5": ["Moto", "Pneus", "Électricité"], "9": ["Moto", "Pneus", "Santé"]}


def etat_vide():
    return {"programme": dict(PROGRAMME), "essais": {k: list(v) for k, v in ESSAIS_ANTERIEURS.items()}, "passages": [], "total_requetes": 0}


def etat_lire(chemin):
    try:
        with open(chemin, encoding="utf-8") as f:
            e = json.load(f)
        base = etat_vide()
        base.update(e)
        return base
    except Exception:
        return etat_vide()


def etat_ecrire(chemin, etat):
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(etat, f, ensure_ascii=False, indent=1, sort_keys=True)


def etat_historique(etat):
    """{territoire: {catégorie: nombre de fois déjà cherchée}} : essais antérieurs + passages du programme."""
    h = {}
    for tid, cats in (etat.get("essais") or {}).items():
        for c in cats:
            h.setdefault(int(tid), {})[c] = h.get(int(tid), {}).get(c, 0) + 1
    for p in etat.get("passages", []):
        for tid, cats in (p.get("secteurs") or {}).items():
            for c in cats:
                h.setdefault(int(tid), {})[c] = h.get(int(tid), {}).get(c, 0) + 1
    return h


def etat_passes_par_territoire(etat):
    """{territoire: nombre de passages (essais compris) où il a été cherché}, en chaînes à largeur fixe pour le tri de choisir_territoires."""
    n = {}
    for tid in (etat.get("essais") or {}):
        n[int(tid)] = n.get(int(tid), 0) + 1
    for p in etat.get("passages", []):
        for tid in p.get("territoires", []):
            n[int(tid)] = n.get(int(tid), 0) + 1
    return {t: f"{k:03d}" for t, k in n.items()}


def programme_autorise(etat, aujourdhui=None):
    """(ok, raison) : plafonds du programme (4 passages, 24 requêtes) et écart minimal entre deux passages."""
    pr = etat.get("programme") or PROGRAMME
    if len(etat["passages"]) >= pr["max_passages"]:
        return False, f"Programme terminé : {len(etat['passages'])} passages déjà faits (maximum {pr['max_passages']})."
    if etat.get("total_requetes", 0) + MAX_REQUETES_PASSAGE > pr["max_requetes"]:
        return False, f"Plafond de {pr['max_requetes']} requêtes atteint ou dépassé par ce passage ({etat.get('total_requetes', 0)} déjà utilisées)."
    if etat["passages"]:
        dernier = date.fromisoformat(etat["passages"][-1]["date"])
        auj = aujourdhui or date.today()
        if (auj - dernier).days < pr.get("ecart_mini_jours", 5):
            return False, f"Dernier passage le {dernier.isoformat()} : moins de {pr.get('ecart_mini_jours', 5)} jours, passage refusé (double lancement ?)."
    return True, ""


def etat_ajoute(etat, res, avant, apres, jour=None):
    """Enregistre un passage terminé. Les crédits viennent du compte SerpApi quand il est lisible, sinon des requêtes lancées."""
    conso = res["requetes_lancees"]
    if avant and apres and avant.get("restantes") is not None and apres.get("restantes") is not None:
        conso = avant["restantes"] - apres["restantes"]
    secteurs = {}
    for b in res["bilan"]:
        secteurs.setdefault(str(b["territoire"]), []).append(b["secteur"])
    confirmees = {}
    for f in res["propositions"]:
        for tid in f.get("recherche", []):
            if (f["destinations"].get(tid) or {}).get("statut") == "confirme":
                confirmees.setdefault(str(tid), []).append(f["hote"])
    etat["passages"].append({
        "numero": len(etat["passages"]) + 1, "date": (jour or date.today()).isoformat(), "territoires": list(res["territoires"]),
        "secteurs": secteurs, "requetes": res["requetes_lancees"], "credits": conso, "non_lus": len(res.get("non_lus") or []),
        "confirmees": {k: sorted(set(v)) for k, v in confirmees.items()}, "a_verifier": len(res["a_verifier"]),
        "duree_lectures_s": (res.get("delais") or {}).get("duree")})
    etat["total_requetes"] = sum(p["requetes"] for p in etat["passages"])
    return etat


def bilan_programme(etat):
    """Nouvelles boutiques confirmées par territoire recherché (sans doublon) et crédits, sur les passages du programme."""
    par = {}
    for p in etat["passages"]:
        for tid, hotes in (p.get("confirmees") or {}).items():
            par.setdefault(int(tid), set()).update(hotes)
    return {"passages": len(etat["passages"]), "requetes": sum(p["requetes"] for p in etat["passages"]),
            "credits": sum(p.get("credits", 0) for p in etat["passages"]),
            "par_territoire": {t: sorted(v) for t, v in sorted(par.items())},
            "total_boutiques": len({h for v in par.values() for h in v})}


def bilan_markdown(etat):
    b = bilan_programme(etat)
    out = [f"# Bilan du programme hebdomadaire — {b['passages']} passage(s)", "",
           f"- Requêtes SerpApi lancées : **{b['requetes']}** sur 24 autorisées ; crédits consommés (compte SerpApi) : **{b['credits']}**.",
           f"- Nouvelles boutiques confirmées (un territoire recherché confirmé au moins) : **{b['total_boutiques']}**.", "",
           "## Nouvelles boutiques confirmées par territoire recherché"]
    tout = {t: b["par_territoire"].get(t, []) for t in sorted({int(t) for p in etat["passages"] for t in p["territoires"]})}
    for t, hotes in tout.items():
        out.append(f"- {NOMS[t]['fr'][0]} : **{len(hotes)}**" + (" — " + ", ".join(hotes) if hotes else ""))
    out += ["", "## Détail par passage"]
    for p in etat["passages"]:
        out.append(f"- Passage {p['numero']} ({p['date']}) : " + " + ".join(NOMS[int(t)]['fr'][0] for t in p["territoires"])
                   + f" — {p['requetes']} requêtes, {p['credits']} crédit(s), {sum(len(v) for v in p['confirmees'].values())} confirmation(s), "
                   f"{p['a_verifier']} à vérifier, {p['non_lus']} site(s) non lu(s).")
    out += ["", "Rien n'a été ajouté à l'annuaire : la validation reste à faire. Programmation terminée après le dernier passage."]
    return "\n".join(out)


def ouvre_ticket(depot, jeton, titre, corps, session=requests):
    try:
        r = session.post(f"https://api.github.com/repos/{depot}/issues", json={"title": titre, "body": corps},
                         headers={"Authorization": f"Bearer {jeton}", "Accept": "application/vnd.github+json"}, timeout=30)
        return r.json().get("html_url") if r.status_code < 300 else None
    except Exception:
        return None



def main():
    a = sys.argv[1:]
    if a[:1] == ["--verifie"] and len(a) == 4:        # essai à blanc d'un site : rien n'est écrit
        rap = verifie_site(a[1], a[2], int(a[3]))
        rap.pop("texte_accueil", None)
        rap["destinations"] = {NOMS_FR(k): v for k, v in rap["destinations"].items()}
        print(json.dumps(rap, ensure_ascii=False, indent=1))
        return
    if a[:1] == ["--rejeu-passage"] and len(a) >= 2:      # rejeu sur des adresses déjà trouvées : AUCUNE requête SerpApi, aucune notification
        with open(a[1], encoding="utf-8") as f:
            adresses = json.load(f)
        boutiques, livraisons = lit_annuaire()
        res = passage_auto([5, 9], "", annuaire=(boutiques, livraisons), rejoue=adresses,
                           delai_site=int(os.environ.get("DELAI_SITE", DELAI_SITE)), delai_total=int(os.environ.get("DELAI_TOTAL", DELAI_TOTAL)))
        rapport = rapport_markdown(res)
        if "\n## Contrôle avant / après" in rapport:      # le contrôle d'abord : c'est ce qu'on veut lire en premier
            tete, _, reste = rapport.partition("\n## Contrôle avant / après")
            ctrl, _, fin = reste.partition("\n\n## ")
            rapport = "## Contrôle avant / après" + ctrl + "\n\n" + tete.lstrip() + ("\n\n## " + fin if fin else "")
        os.makedirs("sortie", exist_ok=True)
        with open("sortie/rapport-rejeu.md", "w", encoding="utf-8") as f:
            f.write(rapport)
        print(rapport)
        if os.environ.get("GITHUB_ACTIONS"):              # lisible sans télécharger d'artefact : annotations du job
            for k in range(0, min(len(rapport), 9 * 3500), 3500):     # 10 annotations au plus par étape, ~4000 caractères chacune
                morceau = rapport[k:k + 3500].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
                print(f"::notice title=rapport-rejeu-{k // 3500}::{morceau}")
        return
    if a[:1] == ["--passage-auto"]:       # passage planifié : « 5,9 » = territoires forcés ; vide = rotation. Lecture seule.
        essai = os.environ.get("ESSAI_NOTIF", "0") == "1"
        cle = os.environ.get("SERPAPI_KEY", "").strip()
        avant = compte_serpapi(cle) if cle else None
        boutiques, livraisons = lit_annuaire()
        cov = couverture(boutiques, livraisons)
        arg = a[1] if len(a) > 1 else ""
        codes_pays = [x for x in re.findall(r"[a-z]{2}", arg.split(":", 1)[1])] if arg.startswith("pays:") else []
        forces = [int(x) for x in re.findall(r"\d+", arg) if int(x) in NOMS] if not codes_pays else []
        fichier_etat = os.environ.get("ETAT_FICHIER", "").strip()
        etat = etat_lire(fichier_etat) if fichier_etat else None
        programme = bool(etat is not None and not forces and not codes_pays)          # rotation + plafonds + enregistrement ; un lancement forcé n'enregistre rien
        historique = etat_historique(etat) if etat is not None else None
        if arg.strip() == "plan":                                  # essai sans requête : plan de rotation + preuve que l'état peut s'écrire
            ok, raison = programme_autorise(etat)
            t = choisir_territoires(cov, etat_passes_par_territoire(etat))
            print("Programme autorisé :", ok, raison)
            for tid in t:
                print(f"Plan {NOMS[tid]['fr'][0]} :", [c for c, _ in secteurs_peu_fournis(cov[tid], {c for b in boutiques for c in (b.get('categories') or [])}, REQUETES_PAR_TERRITOIRE, historique.get(tid))])
            etat["verif_ecriture"] = maintenant()
            etat_ecrire(fichier_etat, etat)
            return
        if programme:
            ok, raison = programme_autorise(etat)
            if not ok:
                print(raison, "Aucune requête lancée.")
                return
        plan_p = plan_pays(codes_pays) if codes_pays else None
        if codes_pays and not plan_p:
            print("Aucun pays reconnu dans", arg, ": rien lancé.")
            return
        territoires = sorted({x["territoire"] for x in plan_p}) if plan_p else (forces or choisir_territoires(cov, etat_passes_par_territoire(etat) if etat is not None else None))
        res = passage_auto(territoires, cle, annuaire=(boutiques, livraisons), budget=Budget(), historique=historique, requetes_pays=plan_p,
                           delai_site=int(os.environ.get("DELAI_SITE", DELAI_SITE)), delai_total=int(os.environ.get("DELAI_TOTAL", DELAI_TOTAL)))
        apres = compte_serpapi(cle) if cle else None
        res["serpapi"] = {"avant": avant, "apres": apres}
        rapport = rapport_markdown(res, avant, apres)
        cle_ecriture = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
        if os.environ.get("AJOUT_AUTO", "") == "1" and cle_ecriture:      # DÉSACTIVÉ par défaut : seulement sur ordre explicite (workflow, entrée ajout_auto = oui)
            import ajout_auto
            from demandes import Base
            sortie_ajouts = ajout_auto.ajoute_boutiques(res, Base(cle_ecriture))
            res["ajouts_auto"] = sortie_ajouts
            rapport += "\n\n" + ajout_auto.texte(sortie_ajouts)
        os.makedirs("sortie", exist_ok=True)
        with open("sortie/rapport-decouverte.md", "w", encoding="utf-8") as f:
            f.write(rapport)
        res_json = json.loads(json.dumps(res, default=lambda o: sorted(o) if isinstance(o, set) else str(o)))
        with open("sortie/rapport-decouverte.json", "w", encoding="utf-8") as f:
            json.dump(res_json, f, ensure_ascii=False, indent=1)
        print(rapport)
        resume = os.environ.get("GITHUB_STEP_SUMMARY")
        if resume:
            with open(resume, "a", encoding="utf-8") as f:
                f.write(rapport + "\n")
        depot, jeton = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_TOKEN", "")
        lien = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{depot}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
                if os.environ.get("GITHUB_RUN_ID") else "")
        url = notifie(res, depot, jeton, rapport, essai=essai, lien_passage=lien) if depot and jeton else None
        print("\nNotification :", url or "non envoyée (rien à signaler, jeton absent ou échec)")
        if programme:
            etat_ajoute(etat, res, avant, apres)
            etat_ecrire(fichier_etat, etat)
            print("État enregistré : passage", len(etat["passages"]), "sur", etat["programme"]["max_passages"], "; requêtes cumulées", etat["total_requetes"])
            if len(etat["passages"]) >= etat["programme"]["max_passages"] and depot and jeton:
                bilan = bilan_markdown(etat)
                with open("sortie/bilan-programme.md", "w", encoding="utf-8") as f:
                    f.write(bilan)
                print(bilan)
                u2 = ouvre_ticket(depot, jeton, f"Bilan des {len(etat['passages'])} passages hebdomadaires de découverte", f"@{depot.split('/')[0]} programme terminé.\n\n" + bilan)
                print("Bilan :", u2 or "ticket non créé")
        return
    if a[:1] == ["--essai-secteurs"] and len(a) == 2:   # « territoire[|requêtes max] » : tous les secteurs, lecture seule
        champs = (a[1].split("|") + [""])[:2]
        tid = int(champs[0])
        rejoue = None
        if champs[1].startswith("rejoue:"):
            with open(champs[1][7:], encoding="utf-8") as f:
                rejoue = json.load(f)["sites"]
        n = int(champs[1]) if champs[1].strip().isdigit() else 12
        lignes, ecartes, notes, bilan = essai_secteurs(tid, os.environ.get("SERPAPI_KEY", "").strip(), max_requetes=n, rejoue=rejoue)
        print(tableau_secteurs(lignes, notes, tid, ecartes, bilan))
        print("\n## Adresses trouvées (JSON, pour rejouer sans SerpApi)")
        print(json.dumps([{"hote": h, "site": v[0], "url": v[1], "requete": v[2], "titre": v[3], "extrait": v[4]}
                          for h, v in getattr(essai_lot, "derniers", {}).items()], ensure_ascii=False))
        return
    if a[:1] == ["--essai-lot"] and len(a) == 2:
        # « territoire|catégorie[|nb de requêtes ciblées en français[|page témoin]] » ; rien n'est écrit
        champs = (a[1].split("|") + ["", "", ""])[:4]
        tid, cat = int(champs[0]), champs[1].strip() or None
        rejoue = None
        if champs[2].startswith("rejoue:"):          # « rejoue:chemin.json » : adresses déjà connues, 0 requête
            with open(champs[2][7:], encoding="utf-8") as f:
                rejoue = json.load(f)["sites"]
            n = 0
        else:
            n = int(champs[2]) if champs[2].strip() else 0
        lignes, ecartes, notes, bilan = essai_lot(tid, cat, os.environ.get("SERPAPI_KEY", "").strip(),
                                                  max_requetes=n or 4, ciblees=bool(n), rejoue=rejoue,
                                                  max_candidats=60 if rejoue else MAX_CANDIDATS)
        tem = temoin(champs[3].strip(), tid) if champs[3].strip() else None
        print(tableau(lignes, notes, tid, cat, ecartes, bilan, tem))
        if rejoue is None:           # pour rejouer plus tard sans dépenser de recherches
            print("\n## Adresses trouvées (JSON, pour rejouer sans SerpApi)")
            print(json.dumps([{"hote": h, "site": v[0], "url": v[1], "requete": v[2], "titre": v[3], "extrait": v[4]}
                              for h, v in getattr(essai_lot, "derniers", {}).items()], ensure_ascii=False))
        return
    from demandes import Base
    cle_base = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
    if not cle_base:
        print("SUPABASE_SERVICE_KEY absente : rien à faire.")
        return
    traite_tous(Base(cle_base), os.environ.get("SERPAPI_KEY", "").strip())


def NOMS_FR(tid):
    return f"{tid} {NOMS[int(tid)]['fr'][0]}"


if __name__ == "__main__":
    main()
