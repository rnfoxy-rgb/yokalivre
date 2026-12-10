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


def serpapi_recherche(q, cle, session=requests):
    if not cle:
        raise ErreurRecherche("cle_absente", "Clé SerpApi absente (secret SERPAPI_KEY du dépôt GitHub) : aucune recherche lancée.")
    try:
        r = session.get(SERPAPI, params={"engine": "google", "q": q, "num": 10, "api_key": cle}, timeout=40)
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
TARIF_POSTAL = re.compile(r"\bems\b|frais de port|\bport (?:offert|gratuit)|\d\s?(?:€|eur|usd|jpy|gbp|cad|aud|chf|xpf|\$|£|¥|円)", re.I)
ZONES_LOCALES = re.compile(r"grande.?terre|petite.?terre|toute l.?ile|sur l.?ile|chantier|mamoudzou|a domicile|sur place", re.I)
TLD_TERRITOIRE = {0: "mq", 1: "gp", 2: "gf", 3: "re", 4: "yt", 7: "pm", 8: "pf", 9: "nc", 10: "wf"}
MONDIAL = re.compile(
    r"worldwide|world wide|ship(?:s|ping)? (?:internationally|globally)|international shipping|"
    r"livraison (?:mondiale|internationale)|weltweit|todo el mundo|en todo el mundo|in tutto il mondo|"
    r"wereldwijd|todo o mundo|全世界|世界中", re.I)
RESTRICTION = re.compile(
    r"minimum|min\.|surcharge|suppl[eé]ment|duties|taxes?|customs|douane|oversized|volumineux|hazard|"
    r"dangerous|lithium|batter|ems\b|air ?mail|surface|only|uniquement|seulement|octroi", re.I)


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
                if GENERIQUE.search(pn) and local != tid:     # « livre principalement…, notamment… » : formule générale
                    res[tid]["vague"].append(brut[:260])
                    res[tid]["restr"].append("formulation générale (« principalement », « notamment ») : à vérifier sur la boutique")
                else:
                    res[tid]["pos"].append(brut[:260])
                    if local == tid:
                        res[tid]["restr"] += restrictions_locales(p)
            elif CONTEXTE.search(p):                   # « délai », « frais », « prix » seuls : pas assez
                res[tid]["vague"].append(brut[:260])
            else:
                res[tid]["vague"].append(brut[:260])
            if RESTRICTION.search(p) and not menu_probable(brut):
                res[tid]["restr"].append(brut[:200])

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
    return res, global_excl, global_vague


DISTANCE_LIVRAISON = 150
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


def est_local(tid, nom, hote_site):
    """Boutique installée sur le territoire : extension du pays (.yt…) ou « … à Mayotte » dans son titre."""
    tld = TLD_TERRITOIRE.get(tid)
    if tld and (hote_site or "").endswith("." + tld):
        return True
    return bool(re.search(r"\b(?:a|en|au|aux)\s+(?:" + MOTIFS[tid].pattern + ")", plat(nom or "")))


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


def verifie_site(url_site, url_serp, tid_cible, SiteClasse=Site):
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
    local = tid_cible if est_local(tid_cible, rap["nom"], rap["hote"]) else None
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
        dossier["verifie_le"] = date.today().isoformat()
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
    b = session.get(f"{SUPABASE_URL}/boutiques?select=id,nom,url,lien_echecs&limit=1000", headers=h, timeout=40).json()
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
        origine = (f"livre depuis {NOMS[tid]['fr'][0]} (boutique installée sur place)" if rap.get("local")
                   else "expédie depuis l'extérieur / non précisé")
        lignes.append({"hote": h, "nom": rap.get("nom") or "", "annuaire": annu, "statut": d["statut"], "origine": origine,
                       "preuve": propre(d.get("preuve_url")), "extrait": (d.get("extrait") or "")[:200], "restrictions": " ; ".join(d.get("restrictions") or []),
                       "requete": q})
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
    out.append("| Site | Nom lu | Dans l'annuaire ? | Origine | Livraison | Lien de preuve | Phrase lue | Restrictions |")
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


def main():
    a = sys.argv[1:]
    if a[:1] == ["--verifie"] and len(a) == 4:        # essai à blanc d'un site : rien n'est écrit
        rap = verifie_site(a[1], a[2], int(a[3]))
        rap.pop("texte_accueil", None)
        rap["destinations"] = {NOMS_FR(k): v for k, v in rap["destinations"].items()}
        print(json.dumps(rap, ensure_ascii=False, indent=1))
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
