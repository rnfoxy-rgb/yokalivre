"""Lecture seule : pour les fiches sans délai ou sans frais, extrait de la page
source les passages qui parlent de délai / frais / outre-mer, pour relecture."""
import re
import requests
from bs4 import BeautifulSoup
from recherche import UA, SUPABASE, CLE_PUBLIQUE

H = {"apikey": CLE_PUBLIQUE}
bout = requests.get(f"{SUPABASE}/rest/v1/boutiques", params={"select": "id,nom,source,delai,frais,gratuit_des", "order": "nom"}, headers=H, timeout=25).json()
livr = requests.get(f"{SUPABASE}/rest/v1/livraisons", params={"select": "boutique_id,statut"}, headers=H, timeout=25).json()
livre = {l["boutique_id"] for l in livr if l["statut"] in ("confirme", "declare")}
MOTS = re.compile(r"(outre[- ]mer|dom[- ]?tom|drom|martinique|guadeloupe|r[ée]union|guyane|mayotte|polyn[ée]sie|cal[ée]donie)", re.I)
UTILE = re.compile(r"(\d+\s*(?:à|-|a)\s*\d+\s*jours|\d+\s*jours|\bdélai|\bdelai|frais de port|frais d'envoi|livraison (?:offerte|gratuite)|€|eur\b|tarif)", re.I)
for b in bout:
    if b["id"] not in livre or (b.get("delai") and b.get("frais")) or not b.get("source"):
        continue
    print(f"\n######## {b['id']} | {b['nom']} | manque: {'délai ' if not b.get('delai') else ''}{'frais' if not b.get('frais') else ''} | {b['source']}")
    try:
        r = requests.get(b["source"], headers=UA, timeout=25)
        if r.status_code != 200:
            print("   HTTP", r.status_code); continue
        texte = BeautifulSoup(r.text, "html.parser").get_text(" ", strip=True)
    except Exception as e:
        print("   ERREUR", type(e).__name__); continue
    phrases = re.split(r"(?<=[.!?])\s+|\s{2,}", texte)
    vus = 0
    for i, p in enumerate(phrases):
        if MOTS.search(p) or (UTILE.search(p) and any(MOTS.search(q) for q in phrases[max(0,i-2):i+3])):
            if UTILE.search(p) or MOTS.search(p):
                print("   •", p[:300]); vus += 1
        if vus >= 14: break
    if not vus: print("   (rien de pertinent trouvé)")
