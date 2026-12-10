import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "robot"))
import demandes


class FauxSite:
    def __init__(self, url): self.url = url; self.base = url
    def get(self, u, json_attendu=False): return "ok", "<html><body>Pièces auto moteur frein. Livraison DOM-TOM.</body></html>"


def rapport(terr, glob):
    return {"base": "https://shop.test", "nom": "Shop", "mots_cles": [], "hors_tva": False, "recherche_url": None,
            "alertes": [], "incidents": [], "constats": [{"statut": "ok", "territoires": terr, "global": glob,
                                         "source": "https://shop.test/cgv", "phrase": "Livraison DOM-TOM"}]}


class RegleDomTom(unittest.TestCase):
    def lance(self, terr, glob):
        demandes.inspecte = lambda url: rapport(terr, glob)
        demandes.Site = FauxSite
        p = {"url": "https://shop.test", "nom": "Shop", "mots": "plaquette de frein, moteur", "pays": "France", "territoires": "Martinique"}
        return demandes.examine(p, demandes.charge_lexique(), set(), set())

    def test_domtom_seul_reste_a_verifier(self):
        verdict, raisons, fiche, suite = self.lance([], True)
        self.assertEqual(verdict, "a_verifier")
        self.assertTrue(any("DOM-TOM" in r for r in raisons))

    def test_territoire_nomme_reste_publiable(self):
        verdict, raisons, fiche, suite = self.lance([0], False)
        self.assertNotIn("aucun territoire confirmé", " ".join(raisons))
        self.assertEqual(suite[1]["confirmes"], [0])

    def test_domtom_plus_un_territoire_ne_confirme_que_celui_nomme(self):
        verdict, raisons, fiche, suite = self.lance([0], True)
        self.assertEqual(suite[1]["confirmes"], [0])


if __name__ == "__main__":
    unittest.main()
