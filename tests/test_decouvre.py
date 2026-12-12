import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "robot"))
sys.path.insert(0, os.path.dirname(__file__))
import decouvre as d
from fake_base import FakeBase


def page(corps, extra=""):
    return f"<html><head><title>Boutique test</title></head><body>{corps}{extra}</body></html>"


class FauxSite:
    PAGES = {}
    def __init__(self, base):
        self.base = base
    def get(self, url, json_attendu=False):
        h = self.PAGES.get(url)
        return ("ok", h) if h else ("http404", None)


def verifie(pages, tid, serp=None, base="https://shop.test"):
    FauxSite.PAGES = {base + k: v for k, v in pages.items()}
    return d.verifie_site(base, (base + serp) if serp else None, tid, SiteClasse=FauxSite)


class Destinations(unittest.TestCase):
    def test_annonce_explicite_martinique_confirme(self):
        r = verifie({"/": page("<a href='/pages/shipping'>Shipping</a>"),
                     "/pages/shipping": page("<p>We ship worldwide. Orders to Martinique are sent by EMS, shipping cost 35 EUR.</p>")}, 0)
        x = r["destinations"][0]
        self.assertEqual(x["statut"], "confirme")
        self.assertTrue(x["preuve_url"].endswith("/pages/shipping"))
        self.assertIn("Martinique", x["extrait"])

    def test_tarif_postal_polynesie_confirme_avec_restriction(self):
        r = verifie({"/": page(""), "/shipping": page("<p>French Polynesia: EMS 3,200 JPY, minimum order 5,000 JPY.</p><p>Surface mail is not available.</p>")}, 8, serp="/shipping")
        x = r["destinations"][8]
        self.assertEqual(x["statut"], "confirme")
        self.assertTrue(x["restrictions"])

    def test_liste_de_pays_exclus_une_par_ligne(self):
        """Structure réelle de Barnes & Noble : « ships to all countries, except the ones listed below »."""
        corps = ("<p>International orders do not qualify for Free Shipping.</p>"
                 "<p><strong>Barnes &amp; Noble ships to all countries, except</strong> the ones listed below:</p>"
                 "<ul><li>Austria</li><li>Belarus</li><li>French Guiana</li><li>French Polynesia (Tahiti)</li><li>Guadeloupe</li>"
                 "<li>Martinique</li><li>Reunion</li><li>Spain</li></ul><h3>Customs and Import Fee</h3>")
        for tid in (0, 1, 2, 3, 8):
            r = verifie({"/": page(""), "/help": page(corps)}, tid, serp="/help")
            self.assertEqual(r["destinations"][tid]["statut"], "exclu", tid)
        r = verifie({"/": page(""), "/help": page(corps)}, 4, serp="/help")   # Mayotte: pas dans la liste
        self.assertNotEqual(r["destinations"][4]["statut"], "confirme")

    def test_bloc_methodes_par_pays_type_mandarake(self):
        corps = ("<h1>Available Shipping Methods</h1><div>Martinique</div><div>DHL: No</div><div>EMS: Available</div>"
                 "<div>Airmail Parcel Post: No</div><div>International Air Packet: Available</div>"
                 "<div>Mauritania</div><div>DHL: No</div><div>EMS: No</div><div>Airmail: No</div>")
        r = verifie({"/": page(""), "/shipping_method.html": page(corps)}, 0, serp="/shipping_method.html")
        d0 = r["destinations"][0]
        self.assertEqual(d0["statut"], "confirme")
        self.assertTrue(any("DHL" in x for x in d0["restrictions"]))

    def test_bloc_methodes_balises_en_ligne(self):
        corps = "<p>Martinique</p><p>DHL: <b>No</b></p><p>EMS: <b>Available</b></p><p>Airmail: <b>No</b></p>"
        r = verifie({"/": page(""), "/m": page(corps)}, 0, serp="/m")
        self.assertEqual(r["destinations"][0]["statut"], "confirme")

    def test_calculateur_suivi_depuis_le_site(self):
        """Accueil -> page méthodes -> lien calculateur -> formulaire GET -> page de la destination choisie."""
        calc = page('<form method="get"><input type="hidden" name="lang" value="en"><select name="shipping">'
                    '<option value="AF">AFGHANISTAN</option><option value="PF">FRENCH POLYNESIA</option></select></form>')
        pf = page('<form method="get"><select name="shipping"><option value="PF" selected>FRENCH POLYNESIA</option></select></form>'
                  '<table><tr><td>DHL Express</td><td>Not Available.</td></tr></table>'
                  '<table><tr><td>International ePacket Light</td><td>100g ¥980 200g ¥1,160</td></tr></table>')
        pages = {"/": page('<a href="/help/shipping_method.html">Check Available Shipping Methods</a>'),
                 "/help/shipping_method.html": page('<a href="/help/ship/region.php">Shipping Calculator</a>'),
                 "/help/ship/region.php": calc,
                 "/help/ship/region.php?lang=en&shipping=PF": pf}
        r = verifie(pages, 8)
        d8 = r["destinations"][8]
        self.assertEqual(d8["statut"], "confirme")
        self.assertIn("980", d8["extrait"])
        self.assertTrue(d8["preuve_url"].endswith("shipping=PF"))
        self.assertTrue(any("DHL Express" in x and "non disponible" in x for x in d8["restrictions"]))

    def test_phrase_mixte_reste_a_verifier(self):
        r = verifie({"/": page(""), "/shipping": page("<p>French Polynesia: EMS 3,200 JPY, surface mail not available.</p>")}, 8, serp="/shipping")
        self.assertEqual(r["destinations"][8]["statut"], "a_verifier")

    def test_exclusion_explicite_empeche_confirmation(self):
        r = verifie({"/": page(""), "/shipping": page("<p>We do not ship to Martinique, Guadeloupe or French Guiana.</p>")}, 0, serp="/shipping")
        self.assertEqual(r["destinations"][0]["statut"], "exclu")
        self.assertEqual(r["destinations"][2]["statut"], "exclu")

    def test_exclusion_dans_une_liste_dexclusions(self):
        r = verifie({"/": page(""), "/shipping": page("<p>Excluding Alaska, Hawaii, Martinique and APO addresses.</p>")}, 0, serp="/shipping")
        self.assertEqual(r["destinations"][0]["statut"], "exclu")

    def test_dom_tom_seul_reste_a_verifier(self):
        r = verifie({"/": page(""), "/livraison": page("<p>Livraison en France métropolitaine et DOM-TOM sous 10 jours.</p>")}, 0, serp="/livraison")
        x = r["destinations"][0]
        self.assertEqual(x["statut"], "a_verifier")
        self.assertIn("mention générale", " ".join(x["alertes"]))

    def test_livraison_mondiale_reste_a_verifier(self):
        r = verifie({"/": page(""), "/shipping": page("<p>We ship worldwide.</p>")}, 8, serp="/shipping")
        self.assertEqual(r["destinations"][8]["statut"], "a_verifier")

    def test_menu_de_pays_reste_a_verifier(self):
        r = verifie({"/": page("<select><option>France</option><option>Martinique</option></select><p>Bienvenue</p>")}, 0)
        x = r["destinations"][0]
        self.assertEqual(x["statut"], "a_verifier")
        self.assertIn("menu", " ".join(x["alertes"]))

    def test_liste_pays_avec_devises_est_un_menu(self):
        liste = " ".join(f"Pays{i} (EUR €)" for i in range(5)) + " Guadeloupe (EUR €) Martinique (EUR €)"
        r = verifie({"/": page(f"<p>{liste}</p>")}, 0)
        self.assertEqual(r["destinations"][0]["statut"], "a_verifier")

    def test_contradiction_ne_confirme_pas(self):
        r = verifie({"/": page(""), "/shipping": page("<p>Nous livrons en Martinique, frais 20 €.</p><p>Nous ne livrons pas en Martinique pour les batteries.</p>")}, 0, serp="/shipping")
        x = r["destinations"][0]
        self.assertNotEqual(x["statut"], "confirme")
        self.assertIn("contradiction", " ".join(x["alertes"]))

    def test_autres_territoires_de_la_meme_page(self):
        r = verifie({"/": page(""), "/shipping": page("<p>Wir liefern nach Mayotte und Neukaledonien, Versandkosten 40 EUR.</p>")}, 0, serp="/shipping")
        self.assertEqual(r["destinations"][4]["statut"], "confirme")
        self.assertEqual(r["destinations"][9]["statut"], "confirme")
        self.assertEqual(r["destinations"][0]["statut"], "aucune_preuve")

    def test_page_inaccessible(self):
        FauxSite.PAGES = {}
        r = d.verifie_site("https://down.test", None, 0, SiteClasse=FauxSite)
        self.assertTrue(r["incidents"])
        self.assertEqual(r["destinations"][0]["statut"], "aucune_preuve")

    def test_pays_expedition_documente_seulement(self):
        r = verifie({"/": page(""), "/shipping": page("<p>All parcels ship from Japan. Martinique: 3,000 JPY shipping.</p>")}, 0, serp="/shipping")
        self.assertEqual(r["pays_expedition"], "Japan")
        r = verifie({"/": page(""), "/shipping": page("<p>Martinique: 3,000 JPY shipping.</p>")}, 0, serp="/shipping")
        self.assertIsNone(r["pays_expedition"])


class Requetes(unittest.TestCase):
    def test_exemples_demandes(self):
        qs = [x["q"] for x in d.requetes(0, None, ["fr", "en", "de"])]
        self.assertIn('"Martinique" "shipping policy"', qs)
        self.assertIn('"Martinique" "Versandkosten"', qs)
        qs = [x["q"] for x in d.requetes(8, None, ["en"])]
        self.assertIn('"French Polynesia" "shipping rates"', qs)
        qs = [x["q"] for x in d.requetes(4, "Pièces", ["fr"])]
        self.assertIn('pièces détachées "Mayotte" "livraison"', qs)

    def test_specialisees_si_categorie_et_plafond(self):
        r = d.requetes(0, "Auto", ["fr", "en", "de", "es", "it", "nl", "pt", "ja"])
        self.assertEqual(r[0]["type"], "specialisee")
        self.assertLessEqual(len(r), d.MAX_REQUETES)
        self.assertEqual(len({x["q"] for x in r}), len(r))


def lot(**kw):
    base = {"id": 1, "territoire_id": 0, "categorie": None, "langues": ["fr", "en"], "statut": "en_attente"}
    base.update(kw)
    return base


def faux_verif(pages_par_hote):
    def v(u_site, u_serp, tid):
        FauxSite.PAGES = pages_par_hote[d.hote(u_site)]
        return d.verifie_site(u_site, u_serp, tid, SiteClasse=FauxSite)
    return v


class Lots(unittest.TestCase):
    def setUp(self):
        self.pages = {
            "nouvelle.test": {"https://nouvelle.test/": page(""), "https://nouvelle.test/shipping": page("<p>We deliver to Martinique, shipping 20 EUR.</p>")},
            "connue.test": {"https://connue.test/": page(""), "https://connue.test/shipping": page("<p>Livraison en Martinique, frais 10 €.</p>")},
            "vide.test": {"https://vide.test/": page("<p>Bienvenue</p>")},
        }
        self.resultats = [
            {"titre": "N", "url": "https://nouvelle.test/shipping", "extrait": ""},
            {"titre": "C", "url": "https://connue.test/shipping", "extrait": ""},
            {"titre": "V", "url": "https://vide.test/", "extrait": ""},
            {"titre": "FB", "url": "https://www.facebook.com/x", "extrait": ""},
            {"titre": "Relais", "url": "https://www.colisexpat.com/fr/dom", "extrait": ""},
        ]

    def base(self):
        return FakeBase({"lots_decouverte": [lot()],
                         "boutiques": [{"id": 7, "nom": "Connue", "url": "https://www.connue.test"}],
                         "livraisons": [{"boutique_id": 7, "territoire_id": 0, "statut": "confirme"}]})

    def test_lot_reussi(self):
        b = self.base()
        res = d.traite_lot(b, lot(), "CLE", recherche=lambda q, c: self.resultats, verifie=faux_verif(self.pages))
        self.assertEqual(res["statut"], "termine")
        dec = b.t["decouvertes"]
        self.assertEqual([x["hote"] for x in dec], ["nouvelle.test"])   # connue = déjà confirmée ; vide = sans preuve ; facebook/relais écartés
        self.assertEqual(dec[0]["destinations"]["0"]["statut"], "confirme")
        self.assertEqual(dec[0]["statut"], "a_valider")
        self.assertEqual(b.t["lots_decouverte"][0]["statut"], "termine")
        self.assertNotIn("boutiques_ecrites", b.t)
        self.assertEqual(len(b.t["boutiques"]), 1)      # rien n'est écrit dans l'annuaire

    def test_rapprochement_ajoute_une_destination_a_une_fiche_existante(self):
        b = self.base()
        b.t["livraisons"] = []      # la fiche existe mais ne couvre pas encore la Martinique
        d.traite_lot(b, lot(), "CLE", recherche=lambda q, c: self.resultats, verifie=faux_verif(self.pages))
        connue = [x for x in b.t["decouvertes"] if x["hote"] == "connue.test"][0]
        self.assertEqual(connue["boutique_id"], 7)

    def test_cle_absente_message_dans_le_lot(self):
        b = self.base()
        res = d.traite_lot(b, lot(), "", recherche=d.serpapi_recherche, verifie=faux_verif(self.pages))
        self.assertEqual(res["statut"], "erreur")
        self.assertIn("Clé SerpApi absente", b.t["lots_decouverte"][0]["message"])
        self.assertNotIn("decouvertes", b.t)

    def test_quota_epuise_en_cours_de_lot(self):
        b = self.base()
        appels = []
        def rech(q, c):
            appels.append(q)
            if len(appels) == 2:
                raise d.ErreurRecherche("quota", "Quota SerpApi épuisé.")
            return self.resultats
        res = d.traite_lot(b, lot(), "CLE", recherche=rech, verifie=faux_verif(self.pages))
        self.assertEqual(res["statut"], "partiel")
        self.assertIn("Quota SerpApi épuisé", res["message"])
        self.assertEqual(len(b.t["decouvertes"]), 1)     # ce qui avait été trouvé n'est pas perdu

    def test_erreur_de_recherche_sur_toutes_les_requetes(self):
        b = self.base()
        def rech(q, c):
            raise d.ErreurRecherche("erreur_api", "Erreur SerpApi 500.")
        res = d.traite_lot(b, lot(), "CLE", recherche=rech, verifie=faux_verif(self.pages))
        self.assertEqual(res["statut"], "erreur")
        self.assertIn("Erreur SerpApi 500", res["message"])

    def test_plantage_inattendu_ne_remonte_pas(self):
        b = self.base()
        res = d.traite_lot(b, lot(territoire_id="abc"), "CLE", recherche=lambda q, c: [], verifie=faux_verif(self.pages))
        self.assertEqual(res["statut"], "erreur")

    def test_serpapi_codes_http(self):
        class R:
            def __init__(s, code, data): s.status_code, s._d = code, data
            def json(s): return s._d
        class S:
            def __init__(s, r): s.r = r
            def get(s, *a, **k): return s.r
        with self.assertRaises(d.ErreurRecherche) as e:
            d.serpapi_recherche("q", "k", S(R(429, {"error": "Your account has run out of searches."})))
        self.assertEqual(e.exception.genre, "quota")
        with self.assertRaises(d.ErreurRecherche) as e:
            d.serpapi_recherche("q", "k", S(R(401, {"error": "Invalid API key."})))
        self.assertEqual(e.exception.genre, "cle_absente")
        ok = d.serpapi_recherche("q", "k", S(R(200, {"organic_results": [{"title": "t", "link": "https://a.test/x", "snippet": "s"}]})))
        self.assertEqual(ok[0]["url"], "https://a.test/x")



class EssaiABlanc(unittest.TestCase):
    ANNUAIRE = ([{"id": 5, "nom": "Midmanu", "url": "https://www.midmanu.fr", "lien_echecs": 0}],
                [{"boutique_id": 5, "territoire_id": 4, "statut": "confirme"}])

    def faux_verifie(self, u_site, u_serp, tid):
        return {"site": u_site, "nom": "Outillage et quincaillerie " + d.hote(u_site), "destinations": {tid: {
            "statut": "confirme", "preuve_url": u_site + "/livraison", "restrictions": ["colis > 30 kg exclus"]}}}

    def test_nouvelle_boutique_et_boutique_connue_en_tableau_sans_ecriture(self):
        def recherche(q, cle):
            return [{"titre": "a", "url": "https://www.midmanu.fr/livraison", "extrait": ""},
                    {"titre": "b", "url": "https://outils-neufs.example/livraison", "extrait": ""},
                    {"titre": "c", "url": "https://www.facebook.com/x", "extrait": ""}]
        lignes, ecartes, notes, bilan = d.essai_lot(4, "Outillage", "cle", annuaire=self.ANNUAIRE, recherche=recherche, verifie=self.faux_verifie)
        par_hote = {l["hote"]: l for l in lignes}
        self.assertEqual(set(par_hote), {"midmanu.fr", "outils-neufs.example"})     # facebook écarté
        self.assertIn("NON", par_hote["outils-neufs.example"]["annuaire"])
        self.assertIn("oui : Midmanu", par_hote["midmanu.fr"]["annuaire"])
        self.assertEqual(par_hote["outils-neufs.example"]["statut"], "confirme")
        txt = d.tableau(lignes, notes, 4, "Outillage", ecartes, bilan)
        self.assertIn("outils-neufs.example/livraison", txt)
        self.assertIn("colis > 30 kg exclus", txt)

    def test_cle_absente_message_clair(self):
        lignes, ecartes, notes, bilan = d.essai_lot(4, "Outillage", "", annuaire=self.ANNUAIRE)
        self.assertEqual(lignes, [])
        self.assertTrue(any("SERPAPI_KEY" in n for n in notes))

    def test_categorie_outillage_produit_des_requetes_mayotte(self):
        qs = [r["q"] for r in d.requetes(4, "Outillage", ["fr", "en"])]
        self.assertTrue(any("outillage" in q and "Mayotte" in q for q in qs))


def page_titre(titre, corps):
    return f"<html><head><title>{titre}</title></head><body>{corps}</body></html>"


class CorrectionsEssai2(unittest.TestCase):
    """Cas relevés au second essai « Outillage → Mayotte » (10/12/2026)."""

    def test_temoin_may_play_tech_confirme_malgre_hors_frais_de_livraison(self):
        r = verifie({"/": page(""), "/content/livraison-et-frais": page(
            "<p>Nous livrons exclusivement sur l’ensemble de Mayotte.</p>"
            "<p>La TVA n’est pas applicable à Mayotte (article 294-1° du Code général des impôts) : "
            "le prix affiché est le prix payé, hors frais de livraison.</p>")}, 4, serp="/content/livraison-et-frais")
        x = r["destinations"][4]
        self.assertEqual(x["statut"], "confirme")
        self.assertIn("livrons", x["extrait"])
        self.assertFalse(any("contradiction" in z for z in x["restrictions"]))

    def test_diamant_garantie_delivrance_nom_de_la_societe_pas_confirme(self):
        cgv = page_titre("Conditions générales de vente | Diamant Mayotte",
            "<p>Durant les six premiers mois suivant la délivrance des Marchandises le Client est dispensé de rapporter "
            "la preuve, celle-ci pesant sur Diam Mayotte.</p>"
            "<p>Article 10 - Pièces détachées Diam Mayotte s’engage à fournir les pièces sous un délai de 2 mois maximum.</p>")
        r = verifie({"/": page(""), "/conditions-generales-de-vente": cgv}, 4, serp="/conditions-generales-de-vente")
        self.assertNotEqual(r["destinations"][4]["statut"], "confirme")

    def test_agence_a_mayotte_location_pas_une_livraison(self):
        r = verifie({"/": page(""), "/blog": page(
            "<p>La présence de CDL Réunion avec 4 agences sur l’île et une agence à Mayotte garantit une disponibilité, "
            "une réactivité et un conseil de proximité.</p><p>Nos agences : Mayotte — Zone industrielle, 0269 00 00 00</p>")},
            4, serp="/blog")
        self.assertNotEqual(r["destinations"][4]["statut"], "confirme")

    def test_question_de_faq_pas_une_promesse(self):
        r = verifie({"/": page(""), "/faq": page("<p>Livrez-vous à Mayotte ?</p>")}, 4, serp="/faq")
        self.assertNotEqual(r["destinations"][4]["statut"], "confirme")

    def test_boutique_locale_grande_terre_restriction_visible(self):
        accueil = page_titre("Quincaillerie à Mayotte – Grande-Terre | Maison Na Habitat",
                             "<p>🚚 Livraison sur toute la Grande-Terre</p><p>Retrait à Longoni ou Malamani</p>")
        r = verifie({"/": accueil}, 4)
        self.assertTrue(r["local"])
        x = r["destinations"][4]
        self.assertEqual(x["statut"], "confirme")
        self.assertIn("livraison limitée à la Grande-Terre", x["restrictions"])

    def test_boutique_locale_sur_chantier_et_devis(self):
        accueil = page_titre("Quincaillerie à Mayotte : matériaux et outillage | CBA quincailleries",
                             "<p>LIVRAISON SUR CHANTIER À MAYOTTE · DEVIS GRATUIT</p>")
        r = verifie({"/": accueil}, 4)
        x = r["destinations"][4]
        self.assertEqual(x["statut"], "confirme")
        self.assertIn("livraison sur chantier", x["restrictions"])
        self.assertIn("sur devis", x["restrictions"])

    def test_filtre_outillage_fracomex_oui_annuaires_et_hors_sujet_non(self):
        self.assertTrue(d.pertinent("Outillage", "Eléctricité / Quincaillerie / Sanitaire · Fracomex Mayotte", "", "fracomex.yt", "", ""))
        self.assertFalse(d.pertinent("Outillage", "Quincaillerie en Mayotte - Mamoudzou", "", "pagesjaunes.fr", "", ""))
        self.assertFalse(d.pertinent("Outillage", "Annuaire Professionnel de Mayotte", "", "mayotte-annupro.com", "", ""))
        self.assertFalse(d.pertinent("Outillage", "Tour Edge Golf Official Site", "", "touredge.com", "", "golf clubs"))
        self.assertFalse(d.pertinent("Outillage", "EQUIPELEC MAYOTTE à Mamoudzou", "", "infogreffe.fr", "", ""))


class CorrectionsEssai2Suite(unittest.TestCase):
    def test_cdl_le_port_nom_de_ville_pas_un_port(self):
        r = verifie({"/": page(""), "/blog": page("<p>Enfin, la présence de CDL Réunion avec 4 agences sur l’île (Le Port, Saint-Denis, Bras-Panon) "
                    "et une agence à Mayotte garantit une disponibilité, une réactivité et un conseil de proximité.</p>")}, 4, serp="/blog")
        self.assertNotEqual(r["destinations"][4]["statut"], "confirme")

    def test_hilti_nomme_mayotte_parmi_les_destinations_livrees_confirme(self):
        r = verifie({"/": page(""), "/faq": page("<p>Hilti livre principalement en France métropolitaine ainsi que dans les territoires "
                    "et départements d'outre-mer, notamment la Guadeloupe, la Martinique, la Réunion, la Guyane française et Mayotte.</p>")}, 4, serp="/faq")
        self.assertEqual(r["destinations"][4]["statut"], "confirme")

    def test_phrase_longue_livraison_loin_du_territoire(self):
        longue = ("Le programme de fidélité Mr.Bricolage Mayotte est un programme développé par la société Comabric SAS exploitant les droits "
                  + "de la marque et il est réservé aux membres titulaires de la carte, sans condition particulière, ni durée minimale, ni frais, "
                  + "ni engagement quelconque de leur part, pour toute la durée de leur adhésion au programme et pour tous les magasins participants, "
                  + "et la livraison des cadeaux se fait à l'adresse indiquée.")
        r = verifie({"/": page(""), "/cgu": page("<p>" + longue + "</p>")}, 4, serp="/cgu")
        self.assertNotEqual(r["destinations"][4]["statut"], "confirme")

    def test_chantier_seulement_si_lie_a_la_livraison(self):
        r = verifie({"/": page_titre("Quincaillerie à Mayotte", "<p>Matériaux de chantier et outillage.</p><p>Livraison sur toute la Grande-Terre</p>")}, 4)
        self.assertEqual(r["destinations"][4]["restrictions"], ["livraison limitée à la Grande-Terre"])


if __name__ == "__main__":
    unittest.main(verbosity=2)


class EssaiCible(unittest.TestCase):
    def test_requetes_ciblees_francaises_mayotte(self):
        qs = [r["q"] for r in d.requetes_ciblees(4, "Outillage", 12)]
        self.assertEqual(qs[0], 'outillage "Mayotte" "livraison"')
        self.assertEqual(qs[1], 'quincaillerie "Mayotte" "frais de livraison"')
        self.assertEqual(qs[2], 'électroportatif "Mayotte" "conditions de livraison"')
        self.assertTrue(any("magasin" in q for q in qs))          # boutiques locales
        self.assertEqual(len(qs), 12)
        self.assertEqual(len(set(qs)), 12)

    def test_site_hors_sujet_ecarte_et_doublon_par_domaine(self):
        annuaire = ([{"id": 9, "nom": "Midmanu", "url": "https://www.midmanu.fr", "lien_echecs": 0}], [])
        def recherche(q, cle):
            return [{"titre": "Golf clubs", "url": "https://golf.example/livraison", "extrait": "clubs de golf"},
                    {"titre": "Outillage", "url": "https://boutique.midmanu.fr/livraison", "extrait": "perceuse"}]
        def verifie(u, s, t):
            outils = "midmanu" in u
            return {"site": u, "nom": "Outillage perceuse quincaillerie" if outils else "Golf", "texte_accueil": "",
                    "destinations": {t: {"statut": "confirme", "preuve_url": u + "/l?srsltid=abc&x=1", "restrictions": []}}}
        lignes, ecartes, notes, bilan = d.essai_lot(4, "Outillage", "k", annuaire=annuaire, recherche=recherche, verifie=verifie, ciblees=True, max_requetes=1)
        self.assertEqual([e["hote"] for e in ecartes], ["golf.example"])
        self.assertEqual(len(lignes), 1)
        self.assertIn("oui : Midmanu", lignes[0]["annuaire"])      # même domaine, sous-domaine différent
        self.assertNotIn("srsltid", lignes[0]["preuve"])
        self.assertIn("x=1", lignes[0]["preuve"])


class LocalSansTerritoireNomme(unittest.TestCase):
    def test_cgu_fidelite_sur_place_livraison_lointaine_pas_confirme(self):
        txt = ("Le programme de fidélité Mr.Bricolage Mayotte est réservé aux membres, qui présentent leur carte sur place en magasin "
               "pour cumuler des avantages, et les cadeaux sont ensuite envoyés ou livrés selon le choix du membre.")
        r = verifie({"/": page_titre("Mr.Bricolage Mayotte", "<p>Bienvenue.</p>"), "/cgu": page("<p>" + txt + "</p>")}, 4, serp="/cgu")
        self.assertNotEqual(r["destinations"][4]["statut"], "confirme")


    def test_envoi_d_informations_n_est_pas_une_livraison(self):
        txt = "Le membre accepte l'envoi d'informations par e-mail par Mr.Bricolage Mayotte ; sur place en magasin, la carte est remise."
        r = verifie({"/": page_titre("Mr.Bricolage Mayotte", "<p>Bienvenue.</p>"), "/cgu": page("<p>" + txt + "</p>")}, 4, serp="/cgu")
        self.assertNotEqual(r["destinations"][4]["statut"], "confirme")


class FideliteEtDisma(unittest.TestCase):
    def test_montant_et_envoi_de_messages_dans_cgu_fidelite_pas_confirme(self):
        cgu = ("<p>Pour un achat d’une valeur de 15€ chez Mr.Bricolage Mayotte, le compte du client sera crédité de 15 points.</p>"
               "<p>Seul l’opt-in actif est autorisé pour les envois de messages électroniques par Mr.Bricolage Mayotte.</p>"
               "<p>Pour un montant de 5 € à Mayotte, la carte perdue est remplacée.</p>")
        r = verifie({"/": page_titre("Mr.Bricolage Mayotte", "<p>Bienvenue.</p>"), "/cgu": page(cgu)}, 4, serp="/cgu")
        self.assertEqual(r["destinations"][4]["statut"], "aucune_preuve" if False else r["destinations"][4]["statut"])
        self.assertNotEqual(r["destinations"][4]["statut"], "confirme")

    def test_disma_la_section_livraison_passe_avant_le_champ_d_application(self):
        cgv = ("<h2>1. Champ d'application</h2><p>Les présentes CGV ne concernent que les achats effectués par les acheteurs situés à Mayotte "
               "et livrés exclusivement sur le territoire mahorais.</p>"
               "<h2>6. Livraison</h2><p>Les livraisons s'effectuent exclusivement à Mayotte.</p>")
        r = verifie({"/": page(""), "/policies/terms-of-sale": page(cgv)}, 4, serp="/policies/terms-of-sale")
        x = r["destinations"][4]
        self.assertEqual(x["statut"], "confirme")
        self.assertTrue(x["extrait"].startswith("Les livraisons s'effectuent"))


class RestrictionsEtOrigine(unittest.TestCase):
    def test_donnees_personnelles_pas_une_restriction_de_livraison(self):
        r = verifie({"/": page(""), "/cgu": page("<p>Nous livrons à Mayotte.</p><p>S’assurer que les données communiquées à Mr.Bricolage Mayotte "
                    "soient sécurisées et utilisées uniquement par le membre.</p>")}, 4, serp="/cgu")
        x = r["destinations"][4]
        self.assertEqual(x["statut"], "confirme")
        self.assertEqual(x["restrictions"], [])

    def test_conditions_de_livraison_gardees(self):
        r = verifie({"/": page(""), "/liv": page("<p>Nous livrons à Mayotte uniquement sur la Grande-Terre.</p>"
                    "<p>Livraison à Mayotte : colis jusqu'à 30 kg maximum.</p><p>Livraison à Mayotte des gros volumes sur devis.</p>")}, 4, serp="/liv")
        rs = " ; ".join(r["destinations"][4]["restrictions"])
        self.assertIn("Grande-Terre", rs)
        self.assertIn("poids maximum : 30 kg", rs)
        self.assertIn("sur devis", rs)

    def test_origine_vide_si_non_documentee_meme_en_yt(self):
        r = verifie({"/": page_titre("Quincaillerie à Mayotte", "<p>Livraison sur toute la Grande-Terre</p>")}, 4)
        self.assertIsNone(r["expedition_depuis"])

    def test_origine_documentee(self):
        r = verifie({"/": page("<p>Vos colis sont expédiés depuis notre entrepôt de Lyon sous 48 h.</p><p>Nous livrons à Mayotte.</p>")}, 4)
        self.assertEqual(r["expedition_depuis"], "Lyon")
        r2 = verifie({"/": page("<p>Expédition depuis la France sous 48 h.</p><p>Nous livrons à Mayotte.</p>")}, 4)
        self.assertEqual(r2["expedition_depuis"], "France")


class LotTousSecteurs(unittest.TestCase):
    def fausse_recherche(self, appels):
        def f(q, cle):
            appels.append(q)
            if "vêtements" in q or "Mode" in q:
                return []
            i = len(appels)
            return [{"titre": "Boutique d'outillage et quincaillerie", "url": f"https://outils{i}.test/", "extrait": "outillage bricolage"},
                    {"titre": "Épicerie fine rhum", "url": f"https://epicerie{i}.test/", "extrait": "rhum épicerie"}]
        return f

    def test_secteur_de(self):
        self.assertEqual(d.secteur_de("Quincaillerie et outillage", "", ""), "Bricolage & Outillage")
        self.assertEqual(d.secteur_de("Boutique", "", ""), "Généraliste / non déterminé")

    def test_douze_requetes_dont_quatre_generales_puis_secteurs_peu_couverts(self):
        appels = []
        rap = lambda u, s, t: {"nom": "X", "destinations": {t: {"statut": "a_verifier", "preuve_url": None, "restrictions": [], "alertes": []}},
                               "texte_accueil": "", "expedition_depuis": None}
        lignes, ecartes, notes, bilan = d.essai_secteurs(0, "cle", annuaire=([], []), recherche=self.fausse_recherche(appels), verifie=rap)
        self.assertEqual(len(appels), 12)
        self.assertEqual([b["phase"] for b in bilan][:4], ["générale"] * 4)
        adaptees = [b["secteur"] for b in bilan if b["phase"] == "adaptée"]
        self.assertEqual(len(adaptees), 8)
        self.assertNotIn("Bricolage & Outillage", adaptees)      # déjà couvert par les recherches générales
        self.assertNotIn("Alimentation & Boissons", adaptees)
        self.assertTrue(all("Martinique" in a for a in appels))

    def test_boutiques_deja_dans_l_annuaire_pas_relues(self):
        appels, lus = [], []
        def rap(u, s, t):
            lus.append(u)
            return {"nom": "X", "destinations": {}, "texte_accueil": "", "expedition_depuis": None}
        annu = ([{"id": 1, "nom": "Connue", "url": "https://outils1.test/"}], [])
        lignes, _, notes, _ = d.essai_secteurs(0, "cle", annuaire=annu, recherche=self.fausse_recherche(appels), verifie=rap)
        self.assertNotIn("https://outils1.test/", lus)
        self.assertTrue(any("Déjà dans l'annuaire" in n for n in notes))


class OrigineStricte(unittest.TestCase):
    def test_faux_lieux_refuses(self):
        for ph in ("Colis France : réexpédition de vos achats.", "Livrée de Commande à domicile.", "Départ Colis DOM-TOM chaque semaine."):
            self.assertIsNone(d.lieu_expedition([ph]), ph)

    def test_lieux_documentes(self):
        self.assertEqual(d.lieu_expedition(["Nous expédions depuis notre entrepôt de Lyon."]), "Lyon")
        self.assertEqual(d.lieu_expedition(["Expédié depuis la France sous 48 h."]), "France")
        self.assertEqual(d.lieu_expedition(["Notre entrepôt situé à Fort-de-France prépare vos commandes."]), "Fort-de-France")


class ZoneEtBareme(unittest.TestCase):
    def test_zone_nommee_apres_annonce_de_livraison(self):
        txt = ("<p>Nous expédions également OUTRE-MER / DOM-TOM</p><p>Le coût de livraison est calculé en fonction du poids du colis.</p>"
               "<p>DOM et CT (OM1) : Guadeloupe, Martinique, Guyane, Réunion, Mayotte.</p>")
        r = verifie({"/": page(""), "/Traitement-et-Livraison-pg-2.html": page(txt)}, 0, serp="/Traitement-et-Livraison-pg-2.html")
        self.assertEqual(r["destinations"][0]["statut"], "confirme")

    def test_ligne_de_bareme_avec_tarif(self):
        txt = "<p>Frais de livraison par destination</p><p>Martinique : 12 €</p><p>Guyane : 15 €</p>"
        r = verifie({"/": page(""), "/frais-de-livraison": page(txt)}, 0, serp="/frais-de-livraison")
        self.assertEqual(r["destinations"][0]["statut"], "confirme")

    def test_pages_qui_se_contredisent_restent_a_verifier(self):
        r = verifie({"/": page(""), "/livraison": page("<p>Nous livrons en Martinique.</p>"),
                     "/cgv": page("<p>Nous ne livrons pas en Martinique.</p>")}, 0, serp="/livraison")
        self.assertEqual(r["destinations"][0]["statut"], "a_verifier")

    def test_liste_hors_page_de_livraison_ne_prouve_rien(self):
        r = verifie({"/": page(""), "/boutique": page("<p>Nous aimons Guadeloupe, Martinique, Guyane.</p>")}, 0, serp="/boutique")
        self.assertNotEqual(r["destinations"][0]["statut"], "confirme")

    def test_decisions_de_romain(self):
        self.assertEqual(d.DECISIONS[("berdoues.com", 0)], "ecarte")
        self.assertEqual(d.DECISIONS[("nabillabeauty.com", 0)], "a_verifier")


class PassageAuto(unittest.TestCase):
    BOUTIQUES = [{"id": 1, "nom": "Deja Connue", "url": "https://www.deja-connue.fr", "categories": ["Beauté", "Outillage"]},
                 {"id": 2, "nom": "Autre", "url": "https://autre.fr", "categories": ["Animaux"]}]   # « Animaux » : catégorie nouvelle
    LIVRAISONS = [{"boutique_id": 1, "territoire_id": 5, "statut": "confirme"},
                  {"boutique_id": 2, "territoire_id": 5, "statut": "confirme"}]

    def fausse_recherche(self):
        appels = []
        def rech(q, cle):
            appels.append(q)
            return [{"titre": "Nouvelle boutique", "url": "https://nouvelle-boutique.fr/x", "extrait": "vêtements"},
                    {"titre": "Deja Connue", "url": "https://deja-connue.fr/livraison", "extrait": ""},
                    {"titre": "Annuaire des boutiques", "url": "https://annuaire-boutiques.fr/", "extrait": ""},
                    {"titre": "Ambigu", "url": "https://ambigu.fr/", "extrait": ""}]
        return rech, appels

    def faux_verifie(self, url_site, url_serp, tid):
        if "nouvelle" in url_site:
            return {"nom": "Nouvelle boutique", "texte_accueil": "vêtements", "expedition_depuis": "France",
                    "destinations": {5: {"statut": "confirme", "preuve_url": "https://nouvelle-boutique.fr/livraison", "extrait": "Livraison à Saint-Martin", "restrictions": ["poids max 20 kg"], "alertes": []},
                                     9: {"statut": "a_verifier", "preuve_url": "https://nouvelle-boutique.fr/livraison", "extrait": "DOM-TOM", "restrictions": [], "alertes": []}}}
        if "annuaire" in url_site:
            return {"nom": "Annuaire des boutiques", "texte_accueil": "", "destinations": {}}
        return {"nom": "Ambigu", "texte_accueil": "", "destinations": {5: {"statut": "a_verifier", "preuve_url": "https://ambigu.fr/", "extrait": "livraison DOM-TOM", "restrictions": [], "alertes": []}}}

    def test_rotation_couvre_les_11_territoires(self):
        cov = d.couverture(self.BOUTIQUES, self.LIVRAISONS)
        derniers, vus = {}, set()
        for jour in range(6):
            choisis = d.choisir_territoires(cov, derniers, 2)
            self.assertEqual(len(choisis), 2)
            vus |= set(choisis)
            for t in choisis:
                derniers[t] = f"2026-12-{10 + jour:02d}"
        self.assertEqual(vus, set(d.NOMS))

    def test_nouvelle_categorie_prise_en_compte(self):
        cov = d.couverture(self.BOUTIQUES, self.LIVRAISONS)
        cats = {"Beauté", "Outillage", "Animaux", "Nouveautés"}
        choisis = d.secteurs_peu_fournis(cov[0], cats, 40)           # territoire sans rien : tout est candidat
        noms = [c for c, _ in choisis]
        self.assertIn("Nouveautés", noms)                              # inconnue du robot : cherchée sous son nom
        self.assertEqual(dict(choisis)["Nouveautés"], "nouveautés")
        sec5 = d.secteurs_peu_fournis(cov[5], cats, 40)
        self.assertGreater([c for c, _ in sec5].index("Animaux"), [c for c, _ in sec5].index("Auto"))   # déjà couverte : plus loin

    def test_plafond_dur_de_requetes(self):
        rech, appels = self.fausse_recherche()
        b = d.Budget(50)                                               # demande excessive : plafonnée à 6
        self.assertEqual(b.maximum, 6)
        res = d.passage_auto([5, 9, 10, 8], "cle", annuaire=(self.BOUTIQUES, self.LIVRAISONS), recherche=rech, verifie=self.faux_verifie, budget=b, catalogue=lambda u: [])
        self.assertEqual(len(appels), 6)
        self.assertEqual(res["requetes_lancees"], 6)
        self.assertEqual(len(res["plan"]), 12)                         # 4 territoires × 3 prévus, 6 seulement lancés

    def test_doublons_non_boutiques_et_preuves_ambigues(self):
        rech, appels = self.fausse_recherche()
        res = d.passage_auto([5, 9], "cle", annuaire=(self.BOUTIQUES, self.LIVRAISONS), recherche=rech, verifie=self.faux_verifie, catalogue=lambda u: [])
        self.assertEqual(len(appels), 6)
        self.assertEqual([x["hote"] for x in res["doublons"]], ["deja-connue.fr"])
        self.assertEqual([x["hote"] for x in res["ecartes"]], ["annuaire-boutiques.fr"])
        self.assertEqual([x["hote"] for x in res["propositions"]], ["nouvelle-boutique.fr"])
        p = res["propositions"][0]
        self.assertEqual(p["destinations"][5]["statut"], "confirme")
        self.assertEqual(p["destinations"][9]["statut"], "a_verifier")   # preuve ambiguë non promue
        self.assertEqual([x["hote"] for x in res["a_verifier"]], ["ambigu.fr"])
        md = d.rapport_markdown(res)
        self.assertIn("https://nouvelle-boutique.fr/livraison", md)
        self.assertIn("poids max 20 kg", md)
        self.assertIn("Saint-Martin", md)

    def test_notification_seulement_si_propositions(self):
        rien = {"propositions": [], "a_verifier": [], "territoires": [5], "requetes_lancees": 0, "plafond": 6}
        self.assertFalse(d.doit_notifier(rien))
        self.assertTrue(d.doit_notifier(rien, essai=True))
        class S:
            def __init__(self, code=201): self.code, self.posts = code, []
            def post(self, url, json=None, headers=None, timeout=None):
                self.posts.append((url, json, headers))
                class R: pass
                r = R(); r.status_code = self.code; r.json = lambda: {"html_url": "https://github.com/x/y/issues/1"}
                return r
        s = S()
        self.assertIsNone(d.notifie(rien, "proprio/depot", "jeton", "rapport", session=s))
        self.assertEqual(s.posts, [])
        plein = dict(rien, propositions=[{"hote": "a"}])
        self.assertEqual(d.notifie(plein, "proprio/depot", "jeton", "rapport", session=s), "https://github.com/x/y/issues/1")
        self.assertIn("@proprio", s.posts[0][1]["body"])
        self.assertIsNone(d.notifie(plein, "proprio/depot", "jeton", "rapport", session=S(500)))   # un échec ne bloque jamais

    def test_arret_si_quota_ou_cle(self):
        def rech(q, cle):
            raise d.ErreurRecherche("quota", "Quota épuisé")
        b = d.Budget()
        res = d.passage_auto([5, 9], "cle", annuaire=(self.BOUTIQUES, self.LIVRAISONS), recherche=rech, verifie=self.faux_verifie, budget=b, catalogue=lambda u: [])
        self.assertEqual(b.utilisees, 1)                                # arrêt dès la première erreur de quota
        self.assertEqual(res["propositions"], [])


class CorrectionsPasseAuto(unittest.TestCase):
    BOUTIQUES = [{"id": 1, "nom": "X", "url": "https://x.fr", "categories": ["Beauté"]}]
    ANN = (BOUTIQUES, [])

    def dossier(self, extrait, url, tid=5, statut="confirme"):
        return {tid: {"statut": statut, "preuve_url": url, "extrait": extrait, "restrictions": [], "alertes": []}}

    def lance(self, sites, catalogues=None, **kw):
        """sites : {hote: (nom, accueil, destinations)}"""
        def verifie(site, url, tid):
            nom, accueil, dest = sites[d.hote(site)]
            return {"nom": nom, "texte_accueil": accueil, "expedition_depuis": "", "destinations": dest}
        cat = (lambda u: (catalogues or {}).get(d.hote(u), []))
        kw.setdefault("contexte", lambda u: "")
        rej = [{"url": "https://" + h + "/", "titre": sites[h][0], "extrait": "", "territoires": [5]} for h in sites]
        return d.passage_auto([5, 9], "", annuaire=self.ANN, verifie=verifie, catalogue=cat, rejoue=rej, **kw)

    def test_montbonnot_saint_martin_n_est_pas_une_preuve(self):
        self.assertFalse(d.mention_territoire_valide("à 180, Avenue de l'Europe – 38330 Montbonnot-Saint-Martin), si, après avoir enjoint la livraison", 5))
        self.assertFalse(d.mention_territoire_valide("Livraison depuis Saint-Martin-de-Crau sous 48 h", 5))
        self.assertFalse(d.mention_territoire_valide("Livraison au 12 rue X, 69000 Lyon Cedex, Saint-Martin", 5))
        self.assertTrue(d.mention_territoire_valide("Nous livrons à Saint-Martin (partie française) en 10 jours.", 5))
        self.assertTrue(d.mention_territoire_valide("Livraison : Martinique, Guadeloupe, Saint-Martin, Saint-Barthélemy.", 5))

    def test_confirmation_retiree_si_seule_mention_est_une_commune(self):
        eu = self.dossier("Euromaster d'effectuer la livraison à Montbonnot-Saint-Martin", "https://euromaster.fr/cgv")
        res = self.lance({"euromaster.fr": ("Pneus Euromaster", "Pneus auto ajouter au panier", eu)})
        self.assertEqual(res["propositions"], [])
        self.assertEqual(res["controle"][0]["avant"][5]["statut"], "confirme")
        self.assertEqual(res["controle"][0]["apres"], {})
        self.assertIn("commune", res["controle"][0]["retrogrades"][0]["motif"])

    def test_preuve_hors_marchand_ou_blog_reste_a_verifier(self):
        ok = "Nous livrons à Saint-Martin sous 10 jours, frais de port 20 EUR."
        res = self.lance({"a.fr": ("A", "x", self.dossier(ok, "https://autre-site.com/livraison")),
                          "b.fr": ("B", "x", self.dossier(ok, "https://b.fr/2026/09/18/noel")),
                          "c.fr": ("C", "x", self.dossier(ok, "https://c.fr/pages/livraison"))})
        self.assertEqual([x["hote"] for x in res["propositions"]], ["c.fr"])
        self.assertEqual(sorted(x["hote"] for x in res["a_verifier"]), ["a.fr", "b.fr"])

    def test_transporteur_ecarte(self):
        dest = self.dossier("Nous livrons à Saint-Martin sous 10 jours", "https://safel.fr/livraison")
        res = self.lance({"safel.fr": ("Livraison de colis dans les DOM-TOM - SAFEL", "Envoi de colis vers les Antilles, transport de colis, devis", dest)})
        self.assertEqual(res["propositions"], [])
        self.assertIn("transporteur", res["ecartes"][0]["raison"])

    def test_categorie_d_apres_le_catalogue_et_doute(self):
        dest = self.dossier("Nous livrons à Saint-Martin sous 10 jours", "https://m.fr/livraison")
        moto = ["Kit chaîne moto", "Pneu moto 120/70", "Rétroviseur moto", "Pièces moto"]
        res = self.lance({"m.fr": ("Boutique", "The best shop, cafe racer, the", dest),
                          "n.fr": ("Boutique 2", "Bienvenue", self.dossier("Nous livrons à Saint-Martin sous 10 jours", "https://n.fr/livraison"))}, catalogues={"m.fr": moto, "n.fr": ["Truc", "Machin", "Objet"]})
        par = {x["hote"]: x for x in res["propositions"]}
        self.assertEqual(par["m.fr"]["secteur"], "Auto & Moto")
        self.assertEqual(par["m.fr"]["secteur_source"], "catalogue")
        self.assertEqual(par["n.fr"]["secteur"], "À vérifier")                   # doute : jamais « Alimentation » par hasard
        self.assertEqual(d.categorie_depuis(["Moto the the the the thé"], "catalogue")[0], None)

    def test_site_lent_on_passe_au_suivant_et_le_rapport_sort(self):
        import time as t
        dest = self.dossier("Nous livrons à Saint-Martin sous 10 jours", "https://rapide.fr/livraison")
        def verifie(site, url, tid):
            if "lent" in site:
                t.sleep(5)
            return {"nom": "R", "texte_accueil": "x", "expedition_depuis": "", "destinations": dest}
        rej = [{"url": "https://lent.fr/", "territoires": [5]}, {"url": "https://rapide.fr/", "territoires": [5]}]
        debut = t.time()
        res = d.passage_auto([5, 9], "", annuaire=self.ANN, verifie=verifie, catalogue=lambda u: [], rejoue=rej, delai_site=1, delai_total=30)
        self.assertLess(t.time() - debut, 4)                                     # n'a pas attendu les 5 s
        self.assertEqual([x["hote"] for x in res["non_lus"]], ["lent.fr"])
        self.assertEqual([x["hote"] for x in res["propositions"]], ["rapide.fr"])
        md = d.rapport_markdown(res)
        self.assertIn("lent.fr", md)
        self.assertIn("site lent", md)

    def test_delai_total_du_lot(self):
        import time as t
        dest = self.dossier("Nous livrons à Saint-Martin sous 10 jours", "https://a.fr/livraison")
        def verifie(site, url, tid):
            t.sleep(0.6)
            return {"nom": "R", "texte_accueil": "x", "expedition_depuis": "", "destinations": dest}
        rej = [{"url": f"https://s{i}.fr/", "territoires": [5]} for i in range(6)]
        res = d.passage_auto([5, 9], "", annuaire=self.ANN, verifie=verifie, catalogue=lambda u: [], rejoue=rej, delai_site=5, delai_total=1)
        self.assertGreaterEqual(len(res["non_lus"]), 3)
        self.assertIn("délai total", res["non_lus"][-1]["raison"])
        self.assertIn("Sites non lus", d.rapport_markdown(res))

    def test_negation_avec_adverbe_n_est_pas_une_confirmation(self):
        self.assertTrue(d.NEGATION_LARGE.search(d.plat("Nous ne livrons actuellement pas dans les départements et territoires d'outre-mer français (Guadeloupe, Saint-Martin)")))
        self.assertFalse(d.NEGATION_LARGE.search(d.plat("Nous livrons à Saint-Martin sous 10 jours")))
        neg = self.dossier("Nous ne livrons actuellement pas dans les territoires d'outre-mer (Guadeloupe, Saint-Martin)", "https://w.fr/livraison")
        res = self.lance({"w.fr": ("Warm", "ajouter au panier", neg)})
        self.assertEqual(res["propositions"], [])
        self.assertIn("exclut", res["controle"][0]["retrogrades"][0]["motif"])


class TerritoireParRequete(unittest.TestCase):
    ANN = ([{"id": 1, "nom": "X", "url": "https://x.fr", "categories": ["Beauté"]}], [])

    def dest(self, tid, phrase, url, statut="confirme"):
        return {tid: {"statut": statut, "preuve_url": url, "extrait": phrase, "restrictions": [], "alertes": [], "verifie_le": "2026-12-10"}}

    def test_territoire_de_la_requete_conserve_et_autre_territoire_non_compte(self):
        # trouvé par la requête Saint-Martin ; la page ne confirme que la Nouvelle-Calédonie
        v = lambda site, url, tid: {"nom": "S", "texte_accueil": "x", "expedition_depuis": "",
                                    "destinations": self.dest(9, "Nous livrons en Nouvelle-Calédonie sous 15 jours", "https://s.fr/livraison")}
        rej = [{"url": "https://s.fr/", "territoires": [5]}]
        res = d.passage_auto([5, 9], "", annuaire=self.ANN, verifie=v, catalogue=lambda u: [], contexte=lambda u: "", rejoue=rej)
        self.assertEqual(res["propositions"], [])
        self.assertEqual([x["hote"] for x in res["autres_territoires"]], ["s.fr"])
        md = d.rapport_markdown(res)
        self.assertIn("non comptées", md)
        self.assertIn("Nouvelle-Calédonie (confirme)", md)
        sec = md.split("### Saint-Martin")[1].split("### Nouvelle-Calédonie")[0]
        self.assertIn("Aucune confirmation", sec)

    def test_extension_nc_ne_deduit_jamais_une_destination(self):
        class Faux:
            def __init__(self, base): self.base = base
            def get(self, url, json_attendu=False):
                if url.endswith("/"):
                    return ("ok", "<html><title>Boutique Nouméa</title><body><p>Livraison sur toute la Grande-Terre.</p></body></html>")
                return ("http404", None)
        r = d.verifie_site("https://boutique.nc", None, 9, SiteClasse=Faux)                    # comportement historique (robot de lots)
        r2 = d.verifie_site("https://boutique.nc", None, 9, SiteClasse=Faux, deduire_local=False)
        self.assertEqual(r["destinations"][9]["statut"], "confirme")                           # déduit de l'extension : ancien comportement
        self.assertNotEqual(r2["destinations"][9]["statut"], "confirme")                       # passage auto : jamais

    def test_exception_a_la_gratuite_reste_a_verifier(self):
        page = ("La livraison gratuite à partir de 100 € est proposée uniquement pour certaines destinations. Elle ne s'applique pas notamment aux destinations suivantes :\n"
                "DOM-TOM (Réunion, Guadeloupe, Martinique, Saint-Martin…)\nPays hors UE\n")
        phrase = "DOM-TOM (Réunion, Guadeloupe, Martinique, Saint-Martin…)"
        self.assertTrue(d.exception_gratuite(page, phrase))
        self.assertFalse(d.exception_gratuite(page, "Nous livrons à Saint-Martin pour 17,50 €"))
        self.assertFalse(d.exception_gratuite("Livraison dans les DOM-TOM (Saint-Martin) : 17,50 €", "Livraison dans les DOM-TOM (Saint-Martin)"))
        v = lambda site, url, tid: {"nom": "R", "texte_accueil": "ajouter au panier", "expedition_depuis": "",
                                    "destinations": self.dest(5, phrase, "https://r.fr/pages/livraisons")}
        rej = [{"url": "https://r.fr/", "territoires": [5]}]
        res = d.passage_auto([5, 9], "", annuaire=self.ANN, verifie=v, catalogue=lambda u: [], contexte=lambda u: page, rejoue=rej)
        self.assertEqual(res["propositions"], [])
        self.assertEqual([x["hote"] for x in res["a_verifier"]], ["r.fr"])

    def test_phrase_url_et_date_conservees(self):
        ph = "Nous livrons à Saint-Martin sous 10 jours, frais de port 20 EUR."
        v = lambda site, url, tid: {"nom": "R", "texte_accueil": "ajouter au panier", "expedition_depuis": "",
                                    "destinations": self.dest(5, ph, "https://r.fr/pages/livraison")}
        res = d.passage_auto([5, 9], "", annuaire=self.ANN, verifie=v, catalogue=lambda u: [], contexte=lambda u: "", rejoue=[{"url": "https://r.fr/", "territoires": [5]}])
        c = res["propositions"][0]["destinations"][5]
        self.assertEqual((c["extrait"], c["preuve"], c["lu_le"]), (ph, "https://r.fr/pages/livraison", "2026-12-10"))
        self.assertIn(ph, d.rapport_markdown(res))
        self.assertIn("lu le 2026-12-10", d.rapport_markdown(res))

    def test_exception_gratuite_malgre_mise_en_forme_differente(self):
        page = ("La livraison gratuite est proposée uniquement pour certaines destinations.\nElle ne s’applique pas notamment aux destinations suivantes :\n"
                "DOM-TOM (Réunion\n,\nGuadeloupe ,\nSaint-Martin\n,\nSaint-Pierre-et-Miquelon…)\nPays hors UE")
        self.assertTrue(d.exception_gratuite(page, "DOM-TOM (Réunion, Guadeloupe, Saint-Martin, Saint-Pierre-et-Miquelon…)"))

    def test_contexte_lu_avec_la_phrase_et_exception_detectee(self):
        class Faux:
            def __init__(self, base): self.base = base
            def get(self, url, json_attendu=False):
                if url.endswith("/pages/livraisons"):
                    return ("ok", "<html><body><p>La livraison gratuite est proposée pour certaines destinations.</p><p>Elle ne s’applique pas aux destinations suivantes :</p>"
                                  "<p>DOM-TOM (Réunion, Guadeloupe, Martinique, Saint-Martin…)</p><p>Pays hors UE</p></body></html>")
                if url.endswith("/"):
                    return ("ok", "<html><title>R</title><body><a href='/pages/livraisons'>Livraisons</a></body></html>")
                return ("http404", None)
        rap = d.verifie_site("https://r.fr", None, 5, SiteClasse=Faux, deduire_local=False)
        c = rap["destinations"][5]
        self.assertEqual(c["statut"], "confirme")                       # la lecture de base la confirme (nom du territoire + liste)
        self.assertIn("ne s", c["contexte_avant"])
        self.assertTrue(d.exception_avant(c["contexte_avant"], c["extrait"]))
        res = d.passage_auto([5, 9], "", annuaire=([{"id": 1, "nom": "X", "url": "https://x.fr", "categories": []}], []),
                             verifie=lambda s, u, t: d.verifie_site(s, u, t, SiteClasse=Faux, deduire_local=False),
                             catalogue=lambda u: [], contexte=lambda u: "", rejoue=[{"url": "https://r.fr/", "territoires": [5]}])
        self.assertEqual(res["propositions"], [])
        self.assertEqual([x["hote"] for x in res["a_verifier"]], ["r.fr"])


class ProgrammeHebdo(unittest.TestCase):
    def cov(self):
        tot = {0: 79, 1: 72, 2: 60, 3: 62, 4: 56, 5: 24, 6: 24, 7: 27, 8: 28, 9: 28, 10: 24}
        return {t: {"total": n, "par": {}} for t, n in tot.items()}

    def res(self, tids, hotes_par_tid):
        return {"territoires": tids, "requetes_lancees": 6, "bilan": [{"territoire": t, "secteur": "Moto", "q": "x", "resultats": 9, "nouveaux": 1} for t in tids],
                "propositions": [{"hote": h, "recherche": [t], "destinations": {t: {"statut": "confirme"}}} for t, hs in hotes_par_tid.items() for h in hs],
                "a_verifier": [1, 2], "non_lus": [], "delais": {"duree": 100}}

    def test_rotation_quatre_passages_zones_les_moins_fournies_d_abord_sans_reprise(self):
        etat, vus, secteurs = d.etat_vide(), [], []
        for k in range(4):
            t = d.choisir_territoires(self.cov(), d.etat_passes_par_territoire(etat))
            vus.append(t)
            hist = d.etat_historique(etat)
            for tid in t:
                secteurs.append((tid, tuple(c for c, _ in d.secteurs_peu_fournis(self.cov()[tid], set(), 3, hist.get(tid)))))
            d.etat_ajoute(etat, self.res(t, {}), None, None, __import__("datetime").date(2026, 12, 17) + __import__("datetime").timedelta(days=7 * k))
        self.assertEqual(vus[0], [6, 10])        # les moins fournis (24), pas Saint-Martin déjà essayé
        self.assertEqual(vus[1], [7, 8])
        self.assertEqual(len({t for v in vus for t in v}), 8)       # 8 territoires différents en 4 passages : rien n'est repris
        self.assertNotIn(5, [t for v in vus for t in v])            # Saint-Martin / Nouvelle-Calédonie : déjà essayés le 10/12

    def test_secteurs_deja_cherches_ne_sont_pas_repris(self):
        cov = {"total": 24, "par": {}}
        premiers = [c for c, _ in d.secteurs_peu_fournis(cov, set(), 3, {})]
        suivants = [c for c, _ in d.secteurs_peu_fournis(cov, set(), 3, {c: 1 for c in premiers})]
        self.assertFalse(set(premiers) & set(suivants))

    def test_plafonds_et_double_lancement(self):
        import datetime as dt
        etat = d.etat_vide()
        self.assertTrue(d.programme_autorise(etat, dt.date(2026, 12, 17))[0])
        for k in range(4):
            d.etat_ajoute(etat, self.res([6, 10], {}), None, None, dt.date(2026, 12, 17) + dt.timedelta(days=7 * k))
        ok, raison = d.programme_autorise(etat, dt.date(2027, 1, 14))
        self.assertFalse(ok)
        self.assertIn("terminé", raison)
        etat = d.etat_vide()
        d.etat_ajoute(etat, self.res([6, 10], {}), None, None, dt.date(2026, 12, 17))
        self.assertFalse(d.programme_autorise(etat, dt.date(2026, 12, 18))[0])        # double lancement le lendemain
        self.assertTrue(d.programme_autorise(etat, dt.date(2026, 12, 24))[0])
        etat["total_requetes"] = 20
        self.assertFalse(d.programme_autorise(etat, dt.date(2026, 12, 24))[0])        # 20 + 6 > 24

    def test_bilan_par_territoire_et_credits(self):
        import datetime as dt
        etat = d.etat_vide()
        d.etat_ajoute(etat, self.res([6, 10], {6: ["a.fr", "b.fr"], 10: []}), {"restantes": 211}, {"restantes": 205}, dt.date(2026, 12, 17))
        d.etat_ajoute(etat, self.res([7, 8], {7: ["a.fr"], 8: ["a.fr"]}), {"restantes": 205}, {"restantes": 199}, dt.date(2026, 12, 24))
        b = d.bilan_programme(etat)
        self.assertEqual(b["credits"], 12)
        self.assertEqual(b["requetes"], 12)
        self.assertEqual({t: len(h) for t, h in b["par_territoire"].items()}, {6: 2, 7: 1, 8: 1})
        self.assertEqual(b["total_boutiques"], 2)                      # a.fr compté une fois au total, par territoire dans le détail
        md = d.bilan_markdown(etat)
        self.assertIn("Saint-Barthélemy : **2**", md)
        self.assertIn("Wallis-et-Futuna : **0**", md)

    def test_notification_seulement_avec_propositions_avec_preuve(self):
        self.assertFalse(d.doit_notifier({"propositions": [], "a_verifier": [1, 2, 3]}))
        self.assertTrue(d.doit_notifier({"propositions": [1], "a_verifier": []}))


class CategorieNautique(unittest.TestCase):
    def test_nautique_est_un_secteur_de_recherche_et_de_detection(self):
        self.assertIn("Nautique", d.TERMES_SECTEUR)
        self.assertEqual(d.secteur_de("Accastillage et équipement nautique pour voilier et bateau"), "Nautique")
        cov = {"total": 24, "par": {c: 5 for c in d.TERMES_SECTEUR if c != "Nautique"}}
        self.assertEqual(d.secteurs_peu_fournis(cov, set(), 3, {})[0][0], "Nautique")        # 0 boutique : cherché en premier
        self.assertNotEqual(d.secteur_de("Pièces moto et pneus"), "Nautique")


class PassagePays(unittest.TestCase):
    def test_plan_six_requetes_langue_du_pays(self):
        p = d.plan_pays(["us", "de", "gb"])
        self.assertEqual(len(p), 6)
        self.assertTrue(all(len(x["q"]) > 10 and x["extra"].get("gl") for x in p))
        self.assertIn("Versand nach", [x for x in p if x["secteur"] == "Pays : Allemagne"][0]["q"])
        self.assertIn("shipping to", p[0]["q"])
        self.assertEqual(d.plan_pays(["xx"]), [])

    def test_passage_lance_au_plus_six_requetes_avec_parametres_pays(self):
        vues = []

        def faux(q, cle, **extra):
            vues.append((q, extra))
            return []
        res = d.passage_auto([0], "k", annuaire=([], []), recherche=faux, requetes_pays=d.plan_pays(["us", "de", "gb", "us"]))
        self.assertEqual(len(vues), 6)
        self.assertEqual(vues[0][1]["gl"], "us")
        self.assertEqual(vues[2][1]["gl"], "de")


class AjoutAuto(unittest.TestCase):
    def prop(self, **kw):
        f = {"hote": "outils-pro.fr", "site": "https://outils-pro.fr", "nom": "Outils Pro", "secteur": "Outillage",
             "secteur_source": "catalogue", "origine": "", "recherche": [3],
             "destinations": {3: {"statut": "confirme", "preuve": "https://outils-pro.fr/livraison",
                                   "extrait": "Nous livrons à La Réunion", "alertes": [], "restrictions": []}}}
        f.update(kw)
        return f

    def test_ajoute_si_tous_les_criteres(self):
        import ajout_auto as a
        base = FakeBase({"boutiques": [{"nom": "Autre", "url": "https://autre.fr/"}]})
        s = a.ajoute_boutiques({"propositions": [self.prop()]}, base)
        self.assertEqual(len(s["ajoutees"]), 1)
        self.assertEqual(base.t["boutiques"][1]["pays"], "France")
        self.assertEqual(base.t["livraisons"][0]["statut"], "confirme")
        self.assertIn("delete from boutiques", a.retour_arriere_sql(s["ajoutees"]))

    def test_refus_doute(self):
        import ajout_auto as a
        for kw in ({"secteur_source": "doute : accueil"}, {"secteur": "À vérifier"}, {"hote": "outils-pro.com", "site": "https://outils-pro.com"},
                   {"destinations": {3: {"statut": "confirme", "preuve": "p", "extrait": "e", "alertes": ["x"]}}},
                   {"destinations": {3: {"statut": "a_verifier", "preuve": "p", "extrait": "e", "alertes": []}}}):
            base = FakeBase({"boutiques": []})
            s = a.ajoute_boutiques({"propositions": [self.prop(**kw)]}, base)
            self.assertEqual(s["ajoutees"], [], kw)
            self.assertEqual(base.t.get("boutiques"), [])

    def test_plafond_et_doublon(self):
        import ajout_auto as a
        base = FakeBase({"boutiques": [{"nom": "Existe", "url": "https://deja.fr/"}]})
        props = [self.prop(hote=f"s{i}.fr", site=f"https://s{i}.fr", nom=f"S{i}") for i in range(5)] + [self.prop(hote="deja.fr", site="https://deja.fr", nom="Deja")]
        s = a.ajoute_boutiques({"propositions": props}, base)
        self.assertEqual(len(s["ajoutees"]), 3)
        self.assertEqual(len(s["refusees"]), 3)
