"""Audit en lecture seule : liens « Voir la source » et qualité des fiches."""
import collections
import requests
from recherche import boutiques, UA, hote, BLOQUE

def etat(url):
    try:
        r = requests.get(url, headers=UA, timeout=20)
    except requests.exceptions.SSLError:
        return "panne", "SSL"
    except requests.RequestException as e:
        return "panne", type(e).__name__
    if r.status_code in BLOQUE:
        return "bloque", str(r.status_code)
    if r.status_code >= 400:
        return "panne", str(r.status_code)
    if hote(r.url) != hote(url):
        return "panne", "redirige vers " + hote(r.url)
    return "ok", ""

liste = boutiques()
pb = collections.defaultdict(list)
for b in liste:
    s = b.get("source")
    if not s:
        pb["sans source"].append(b["nom"])
    else:
        e, d = etat(s)
        if e == "panne":
            pb["SOURCE CASSÉE"].append(f"{b['nom']} — {s} — {d}")
        elif e == "bloque":
            pb["source non testable (anti-robot)"].append(b["nom"])
    for champ in ("delai", "frais", "pays", "mots_cles"):
        if not b.get(champ):
            pb[f"champ vide : {champ}"].append(b["nom"])
    if not b.get("categories"):
        pb["sans catégorie"].append(b["nom"])
print(f"{len(liste)} boutiques")
for k, v in pb.items():
    print(f"\n== {k} ({len(v)})")
    print("\n".join(v) if k.isupper() or "CASS" in k else ", ".join(v))
