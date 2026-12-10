"""Liste en LECTURE SEULE des fiches existantes concernées par la règle
« DOM-TOM / outre-mer sans territoire confirmé = À vérifier ».

Pour chaque fiche : on relit sa page source, on relève les territoires nommés et les mentions générales,
et on signale les territoires « confirmés » en base que la page ne nomme pas. Rien n'est écrit."""
import os
import sys
from bs4 import BeautifulSoup
from demandes import Base
from inspecte import Site, lit_livraison, TERRITOIRES

cle = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
if not cle:
    sys.exit("SUPABASE_SERVICE_KEY absente.")
base = Base(cle)
boutiques = base.get("boutiques", select="id,nom,url,source", order="nom", limit="500")
livr = base.get("livraisons", select="boutique_id,territoire_id,statut", limit="5000")
par = {}
for l in livr:
    par.setdefault(l["boutique_id"], {})[l["territoire_id"]] = l["statut"]

lignes = {"A": [], "B": [], "C": [], "OK": []}
for b in boutiques:
    conf = sorted(t for t, s in par.get(b["id"], {}).items() if s == "confirme")
    if not b.get("source") or not conf:
        continue
    e, h = Site(b["url"]).get(b["source"])
    if e != "ok" or not h:
        lignes["C"].append(f"{b['nom']} | source illisible ({e}) | {b['source']}")
        continue
    constats = lit_livraison(BeautifulSoup(h, "html.parser").get_text(" "), b["source"])
    nommes = set()
    glob = None
    for c in constats:
        if c["statut"] == "exclu":
            continue
        nommes |= set(c["territoires"])
        if c["global"] and not glob:
            glob = c["phrase"][:110]
    manquants = [t for t in conf if t not in nommes]
    noms = lambda ts: ", ".join(TERRITOIRES[t][0] for t in ts)
    if manquants and glob:
        lignes["A"].append(f"{b['nom']} | confirmés en base mais NON nommés sur la source : {noms(manquants)} | mention « {glob} » | {b['source']}")
    elif manquants:
        lignes["B"].append(f"{b['nom']} | confirmés en base, non retrouvés sur la source : {noms(manquants)} | {b['source']}")
    else:
        lignes["OK"].append(b["nom"])

titres = {"A": "A. Confirmation probablement appuyée sur une mention générale (DOM-TOM / outre-mer)",
          "B": "B. Territoires confirmés en base mais absents de la page source relue (rien de général non plus)",
          "C": "C. Source illisible par le robot (à relire à la main)"}
for k in "ABC":
    print(f"\n### {titres[k]} — {len(lignes[k])}")
    for x in lignes[k]:
        print("-", x)
print(f"\n### Fiches dont la source nomme tous les territoires confirmés — {len(lignes['OK'])}")
