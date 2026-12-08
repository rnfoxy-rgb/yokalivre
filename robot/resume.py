#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Affiche un resume lisible du rapport d'inspection."""
import json
import sys

chemin = sys.argv[1] if len(sys.argv) > 1 else "resultats.json"
with open(chemin, encoding="utf-8") as f:
    boutiques = json.load(f)

print(f"{len(boutiques)} boutiques inspectees\n")

compte = {}
for b in boutiques:
    st = b.get("statut_global", "?")
    compte[st] = compte.get(st, 0) + 1
    marques = []
    if b.get("hors_tva"):
        marques.append("hors-TVA")
    if b.get("local"):
        marques.append("sur place")
    if b.get("affiliation"):
        marques.append("affiliation")
    if b.get("incidents"):
        marques.append(f"{len(b['incidents'])} incident(s)")
    suffixe = ("  [" + ", ".join(marques) + "]") if marques else ""
    print(f"  {st:14s} {(b.get('plateforme') or '-'):12s} {b['url']}{suffixe}")
    for c in b.get("constats", [])[:2]:
        print(f"                 « {c['phrase'][:140]} »")

print()
for st, n in sorted(compte.items()):
    print(f"{st} : {n}")
