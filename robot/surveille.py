# Yokalivré — surveillance des boutiques déjà en base.
#
# Chaque lundi, le robot relit la page source de chaque boutique et
# compare ce qu'il voit avec ce que la base affirme. Il ne corrige
# rien lui-même : il SIGNALE, et un humain tranche. Les règles du
# robot d'inspection s'appliquent : agent honnête, robots.txt
# respecté, deux secondes entre deux requêtes d'un même domaine.
#
# Sorties possibles pour une boutique :
#   ok                  — la page dit toujours la même chose
#   exclusion_apparue   — la base dit « livre », la page dit « hors DOM-TOM »
#   exclusion_disparue  — la base dit « ne livre pas », la page ne le dit plus
#   mention_disparue    — plus aucune mention outre-mer sur la page source
#   hors_tva_change     — la détaxe est apparue ou a disparu
#   source_injoignable  — la page source ne répond plus (déplacée ? supprimée ?)

import json
import sys
import urllib.parse

import requests
from bs4 import BeautifulSoup

from inspecte import Site, lit_livraison, base_de

SUPABASE = "https://mhjwzcftxcbkgoclxvtp.supabase.co"
CLE = "sb_publishable_DafJ7MQeazZQct5PrYRnSA_dS9inKZz"


def boutiques_en_base():
    r = requests.get(
        SUPABASE + "/rest/v1/boutiques",
        params={
            "select": "id,nom,url,source,verifie_le,hors_tva,exclu,sur_place",
            "order": "nom",
        },
        headers={"apikey": CLE, "Authorization": "Bearer " + CLE},
        timeout=25,
    )
    r.raise_for_status()
    return r.json()


def texte_de(html):
    soup = BeautifulSoup(html, "html.parser")
    for balise in soup(["script", "style", "noscript"]):
        balise.decompose()
    return soup.get_text(" ", strip=True)


def surveille(boutique, sites):
    source = (boutique.get("source") or "").strip()
    if not source or not source.startswith("http"):
        return {"nom": boutique["nom"], "verdict": "sans_source"}

    hote = base_de(source)
    if hote not in sites:
        sites[hote] = Site(source)
    statut, html = sites[hote].get(source)

    if statut == "robots":
        # Le site interdit la lecture aux robots : ce n'est pas un
        # changement, c'est structurel. Ces boutiques se vérifient à la
        # main de temps en temps, elles sortent dans une liste à part.
        return {"nom": boutique["nom"], "verdict": "inverifiable_robot",
                "detail": source}
    if statut != "ok":
        return {
            "nom": boutique["nom"],
            "verdict": "source_injoignable",
            "detail": f"{source} ({statut})",
        }

    constats = lit_livraison(texte_de(html), source)
    a_exclusion = any(c["statut"] == "exclu" for c in constats)
    a_positif = any(
        c["statut"] != "exclu" and (c["territoires"] or c["global"]) for c in constats
    )
    hors_tva_vu = any(c.get("hors_tva") for c in constats)

    signaux = []
    if boutique["exclu"]:
        # La base dit « ne livre pas » : l'exclusion doit toujours être là.
        if not a_exclusion:
            if a_positif:
                signaux.append(("exclusion_disparue",
                                "la page ne dit plus « hors DOM-TOM » et parle "
                                "d'outre-mer en positif — peut-être livrent-ils maintenant"))
            else:
                signaux.append(("mention_disparue",
                                "plus de formule d'exclusion ni de mention outre-mer "
                                "sur la page source"))
    else:
        # La base dit « livre » : gare à une exclusion qui apparaît.
        if a_exclusion and a_positif:
            # La page dit les deux à la fois : à relire par un humain,
            # mais moins alarmant qu'une vraie exclusion.
            ph = next(c["phrase"] for c in constats if c["statut"] == "exclu")
            signaux.append(("contradiction",
                            "la page confirme l'outre-mer ET contient « "
                            + ph[:140] + " »"))
        elif a_exclusion:
            ph = next(c["phrase"] for c in constats if c["statut"] == "exclu")
            signaux.append(("exclusion_apparue", "« " + ph[:160] + " »"))
        elif not a_positif:
            signaux.append(("mention_disparue",
                            "la page source ne mentionne plus l'outre-mer"))

    if bool(boutique.get("hors_tva")) != hors_tva_vu and not boutique["exclu"]:
        sens = "apparue" if hors_tva_vu else "disparue"
        signaux.append(("hors_tva_change", f"la facturation hors taxes est {sens} sur la page"))

    if not signaux:
        return {"nom": boutique["nom"], "verdict": "ok"}
    return {
        "nom": boutique["nom"],
        "verdict": signaux[0][0],
        "detail": " ; ".join(s[1] for s in signaux),
        "source": source,
        "verifie_le": boutique.get("verifie_le"),
    }


def main():
    try:
        boutiques = boutiques_en_base()
    except Exception as e:
        print(f"Impossible de lire la base : {type(e).__name__}: {e}")
        sys.exit(1)

    sites = {}
    rapports = []
    for b in boutiques:
        if b.get("sur_place"):
            continue  # les boutiques locales n'ont pas de conditions d'envoi à surveiller
        r = surveille(b, sites)
        rapports.append(r)
        print(f"[{len(rapports)}] {r['nom']}: {r['verdict']}", flush=True)

    with open("surveillance.json", "w", encoding="utf-8") as f:
        json.dump(rapports, f, ensure_ascii=False, indent=1)

    hors_robot = ("ok", "sans_source", "inverifiable_robot")
    changements = [r for r in rapports if r["verdict"] not in hors_robot]
    tranquilles = sum(1 for r in rapports if r["verdict"] == "ok")
    sans_source = sum(1 for r in rapports if r["verdict"] == "sans_source")
    inverifiables = [r for r in rapports if r["verdict"] == "inverifiable_robot"]

    print()
    print("=" * 70)
    print(f"SURVEILLANCE : {len(rapports)} boutiques relues — "
          f"{tranquilles} inchangées, {len(inverifiables)} invérifiables par robot, "
          f"{sans_source} sans page source, {len(changements)} à regarder")
    print("=" * 70)
    for r in changements:
        print()
        print(f"  {r['nom']} — {r['verdict']}")
        print(f"    {r.get('detail', '')}")
        print(f"    source : {r.get('source', '')} (vérifiée le {r.get('verifie_le')})")
    if not changements:
        print("Rien à signaler : les pages sources disent toujours la même chose.")
    if inverifiables:
        print()
        print("Invérifiables par robot (robots.txt) — à revoir à la main de temps en temps :")
        print("  " + ", ".join(r["nom"] for r in inverifiables))


if __name__ == "__main__":
    main()
