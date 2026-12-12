# -*- coding: utf-8 -*-
"""
Yokalivré — ajout automatique des boutiques trouvées par la découverte (DÉSACTIVÉ par défaut).

Ne s'active que si la variable AJOUT_AUTO vaut « 1 » ET que la clé d'écriture est fournie (voir decouvre.py).
Une boutique n'est ajoutée seule que si TOUS les critères sont réunis ; sinon elle reste « proposition » et Romain décide.
Au plus MAX_AJOUTS par passage. Chaque ajout est listé avec son SQL de retour arrière.
"""
import re
from datetime import date
from urllib.parse import urlparse

MAX_AJOUTS = 3

PAYS_TLD = {"fr": "France", "de": "Allemagne", "uk": "Royaume-Uni", "es": "Espagne", "it": "Italie",
            "nl": "Pays-Bas", "be": "Belgique", "ch": "Suisse", "jp": "Japon", "ca": "Canada", "pt": "Portugal",
            "at": "Autriche", "lu": "Luxembourg", "ie": "Irlande", "pl": "Pologne", "se": "Suède", "dk": "Danemark", "au": "Australie"}
LIEUX = {"france": "France", "germany": "Allemagne", "deutschland": "Allemagne", "united kingdom": "Royaume-Uni",
         "uk": "Royaume-Uni", "usa": "États-Unis", "united states": "États-Unis", "japan": "Japon",
         "canada": "Canada", "spain": "Espagne", "italy": "Italie", "netherlands": "Pays-Bas", "belgium": "Belgique"}


def pays_de(fiche):
    """Pays de la boutique, seulement s'il est établi (lieu d'expédition documenté ou extension de pays) ; sinon None."""
    lieu = (fiche.get("origine") or "").strip().lower()
    if lieu in LIEUX:
        return LIEUX[lieu]
    h = (fiche.get("hote") or "").lower()
    m = re.search(r"\.([a-z]{2})$", h)
    if m and m.group(1) in PAYS_TLD:
        return PAYS_TLD[m.group(1)]
    if h.endswith(".co.uk"):
        return "Royaume-Uni"
    return None


def raisons_refus(f, connus_hotes, connus_noms):
    """Liste des raisons pour lesquelles la boutique n'est PAS ajoutée seule (vide = éligible)."""
    r = []
    dest = f.get("destinations") or {}
    cherches = set(f.get("recherche") or [])
    confirmes = [t for t, d in dest.items() if t in cherches and d.get("statut") == "confirme"]
    if not confirmes:
        r.append("aucun territoire recherché confirmé")
    for t in confirmes:
        d = dest[t]
        if d.get("alertes"):
            r.append("alerte sur la preuve : " + "; ".join(d["alertes"])[:100])
        if not d.get("preuve") or not d.get("extrait"):
            r.append("preuve ou phrase manquante")
    if any(d.get("statut") == "a_verifier" for t, d in dest.items() if t in cherches):
        r.append("preuve ambiguë sur un territoire recherché")
    sect = f.get("secteur")
    if not sect or sect == "À vérifier" or str(f.get("secteur_source", "")).startswith("doute"):
        r.append("catégorie douteuse")
    if not str(f.get("site", "")).startswith("https://"):
        r.append("site non sécurisé")
    if not (f.get("nom") or "").strip():
        r.append("nom absent")
    if pays_de(f) is None:
        r.append("pays de la boutique non établi")
    if f.get("hote") in connus_hotes:
        r.append("déjà dans l'annuaire")
    if (f.get("nom") or "").strip().lower() in connus_noms:
        r.append("une boutique porte déjà ce nom")
    return r


def fiche_boutique(f):
    cat = f["secteur"]
    return {"nom": re.sub(r"\s+", " ", f["nom"].strip())[:80], "url": f["site"].rstrip("/") + "/",
            "pays": pays_de(f), "type": "spécialisée", "categories": [cat], "mots_cles": cat.lower(),
            "source": next(d["preuve"] for t, d in sorted(f["destinations"].items()) if d.get("statut") == "confirme"),
            "verifie_le": date.today().isoformat(), "recherche_url": None, "hors_tva": False,
            "exclu": False, "sur_place": False}


def ajoute_boutiques(res, base, maximum=MAX_AJOUTS):
    """Écrit dans la base les propositions éligibles. Rend {ajoutees: [...], refusees: [...]}. Ne lève pas d'exception :
    au premier échec d'écriture, on s'arrête et on le signale."""
    connues = base.get("boutiques", select="nom,url")
    hotes = {urlparse(b["url"]).netloc.lower().removeprefix("www.") for b in connues}
    noms = {b["nom"].lower() for b in connues}
    sortie = {"ajoutees": [], "refusees": [], "erreur": None}
    for f in res.get("propositions", []):
        h = (f.get("hote") or "").removeprefix("www.")
        raisons = raisons_refus(dict(f, hote=h), hotes, noms)
        if not raisons and len(sortie["ajoutees"]) >= maximum:
            raisons = [f"plafond de {maximum} ajouts par passage atteint"]
        if raisons:
            sortie["refusees"].append({"hote": f.get("hote"), "raisons": raisons})
            continue
        try:
            fiche = fiche_boutique(dict(f, hote=h))
            ligne = base.post("boutiques", fiche)[0]
            confirmes = [t for t, d in f["destinations"].items() if t in set(f["recherche"]) and d["statut"] == "confirme"]
            base.post("livraisons", [{"boutique_id": ligne["id"], "territoire_id": t, "statut": "confirme"} for t in confirmes], rendre=False)
        except Exception as e:                      # noqa: BLE001
            sortie["erreur"] = f"{type(e).__name__}: {str(e)[:200]}"
            break
        hotes.add(h)
        noms.add(fiche["nom"].lower())
        sortie["ajoutees"].append({"id": ligne["id"], "nom": fiche["nom"], "url": fiche["url"], "pays": fiche["pays"],
                                   "categorie": fiche["categories"][0], "territoires": confirmes, "preuve": fiche["source"]})
    return sortie


def retour_arriere_sql(ajoutees):
    ids = ", ".join(str(a["id"]) for a in ajoutees)
    return f"delete from livraisons where boutique_id in ({ids});\ndelete from boutiques where id in ({ids});" if ids else ""


def texte(sortie):
    out = ["## Ajouts automatiques", ""]
    if not sortie["ajoutees"]:
        out.append("Aucune boutique ajoutée automatiquement.")
    for a in sortie["ajoutees"]:
        out.append(f"- **{a['nom']}** ({a['url']}) — {a['pays']} · {a['categorie']} · territoires {a['territoires']} · preuve : {a['preuve']}")
    if sortie["ajoutees"]:
        out += ["", "Retour arrière (SQL) :", "```sql", retour_arriere_sql(sortie["ajoutees"]), "```"]
    if sortie["erreur"]:
        out += ["", f"⚠️ Arrêt sur erreur d'écriture : {sortie['erreur']}"]
    for r in sortie["refusees"]:
        out.append(f"- Non ajoutée : {r['hote']} — {' ; '.join(r['raisons'])}")
    return "\n".join(out)
