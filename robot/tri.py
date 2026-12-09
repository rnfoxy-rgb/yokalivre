#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Yokalivré — tri des boutiques déjà en base, avec la logique des inscriptions.

Pour chaque boutique : on relit son nom et ses mots-clés, on en déduit les
univers (lexique.js), et on compare avec ses catégories actuelles.

  - univers MANQUANT  : les mots-clés le portent nettement, la fiche ne l'a pas
                        -> ajouté en mode « applique »
  - univers DOUTEUX   : la fiche l'a, mais aucun mot-clé ne le porte
                        -> signalé seulement, jamais retiré automatiquement
  - Généraliste, Pneus, Loisirs : catégories hors lexique, jamais touchées.

Usage :
  python3 tri.py            # rapport seul, rien n'est écrit
  python3 tri.py applique   # ajoute les univers manquants (SUPABASE_SERVICE_KEY)
"""

import os
import sys

import requests

from demandes import SUPABASE, Base, charge_lexique, classe_mots, choisit_univers, EXCLUSIF

CLE_PUBLIQUE = "sb_publishable_DafJ7MQeazZQct5PrYRnSA_dS9inKZz"


def boutiques():
    r = requests.get(f"{SUPABASE}/rest/v1/boutiques",
                     params={"select": "id,nom,categories,mots_cles,type", "order": "nom"},
                     headers={"apikey": CLE_PUBLIQUE}, timeout=25)
    r.raise_for_status()
    return r.json()


def main():
    applique = len(sys.argv) > 1 and sys.argv[1] == "applique"
    lex = charge_lexique()
    hors_lexique = lambda c: c not in lex

    a_ajouter, douteux, sans_mots = [], [], []
    for b in boutiques():
        cats = list(b.get("categories") or [])
        texte = (b.get("nom") or "") + " " + (b.get("mots_cles") or "")
        gardes, _, univers = classe_mots(texte, lex)
        if len(gardes) < 2:
            sans_mots.append(b["nom"])
            continue
        proposes = choisit_univers(univers)
        poids = dict(univers)
        # Une boutique de modélisme ne prend pas « Auto » ou « Pièces » en plus.
        bloque = set()
        for u, permis in EXCLUSIF.items():
            if u in cats or u in proposes:
                bloque |= {x for x in lex if x not in permis}
        manque = [u for u in proposes if u not in cats and u not in bloque]
        doute = [c for c in cats if not hors_lexique(c) and poids.get(c, 0) == 0]
        if manque:
            a_ajouter.append((b, manque, gardes))
        if doute:
            douteux.append((b["nom"], doute, cats))

    print("=" * 70)
    print(f"TRI — {len(a_ajouter)} fiche(s) où un univers manque, "
          f"{len(douteux)} univers douteux, {len(sans_mots)} fiche(s) sans assez de mots-clés")
    print("=" * 70)
    print("\nUNIVERS MANQUANTS (ajoutés en mode applique) :")
    for b, manque, gardes in a_ajouter:
        print(f"  {b['nom']} : {b.get('categories')} + {manque}   (mots : {', '.join(gardes[:8])})")
    print("\nUNIVERS DOUTEUX (aucun mot-clé ne les porte — à regarder, jamais retirés seuls) :")
    for nom, doute, cats in douteux:
        print(f"  {nom} : {doute} dans {cats}")
    print("\nSANS ASSEZ DE MOTS-CLÉS (le moteur les trouve mal) :")
    print("  " + ", ".join(sans_mots) if sans_mots else "  aucune")

    if applique and a_ajouter:
        cle = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
        if not cle:
            raise SystemExit("SUPABASE_SERVICE_KEY absente")
        base = Base(cle)
        for b, manque, _ in a_ajouter:
            base.patch("boutiques", {"id": f"eq.{b['id']}"},
                       {"categories": list(b.get("categories") or []) + manque})
        print(f"\nAPPLIQUÉ : {len(a_ajouter)} fiche(s) complétée(s).")


if __name__ == "__main__":
    main()
