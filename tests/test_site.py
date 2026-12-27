from html.parser import HTMLParser
from pathlib import Path
import re
import unittest
import json
import tempfile
from unittest.mock import patch
from scripts import publish_catalog

ROOT = Path(__file__).resolve().parents[1]


class SiteParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []
        self.meta = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a":
            self.links.append(attrs)
        if tag == "meta":
            self.meta.append(attrs)


class SiteIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.parser = SiteParser()
        cls.parser.feed(cls.html)
        cls.app = (ROOT / "app.js").read_text(encoding="utf-8")

    def test_discount_sort_uses_real_discount_percentages(self):
        self.assertIn('list = list.filter(product => Number.isFinite(product.discount));', self.app)
        self.assertIn('list.sort((a,b) => b.discount - a.discount);', self.app)

    def test_no_duplicate_ids(self):
        self.assertEqual(len(self.parser.ids), len(set(self.parser.ids)))

    def test_main_interaction_targets_exist(self):
        required = {"main-content", "productGrid", "favoritesToggle",
                    "favoritesCount", "resultCount", "emptyState", "copyPromoText",
                    "shareFeedback", "year"}
        self.assertTrue(required.issubset(set(self.parser.ids)))
        # The catalog search controls must exist and remain connected to the UI.
        self.assertIn("searchInput", self.parser.ids)
        self.assertIn("searchGo", self.parser.ids)
        self.assertIn("clearSearch", self.parser.ids)
        self.assertIn('id="productGrid"', self.html)

    def test_comparison_navigation_points_to_comparison_hub(self):
        self.assertIn('href="#aktualne-porownania">Porównania</a>', self.html)
        self.assertIn('id="aktualne-porownania"', self.html)

    def test_custom_domain_configuration_is_consistent(self):
        self.assertEqual((ROOT / "CNAME").read_text(encoding="utf-8").strip(), "tanievo.pl")
        self.assertIn('href="https://tanievo.pl/"', self.html)
        self.assertIn("https://tanievo.pl/sitemap.xml", (ROOT / "robots.txt").read_text(encoding="utf-8"))

    def test_store_comparison_page_and_komputronik_disclosure(self):
        page = (ROOT / "porownanie-sklepow.html").read_text(encoding="utf-8")
        for term in ("Komputronik", "Acer Nitro V 16S", "Gigabyte A18",
                     "Morele", "OleOle", "afiliacyjnymi Tanievo",
                     "zwykłymi odnośnikami"):
            with self.subTest(term=term):
                self.assertIn(term, page)
        self.assertIn('href="porownanie-sklepow.html"', self.html)

    def test_comparison_engine_has_model_ids_direct_links_and_sorting(self):
        page = (ROOT / "porownywarka.html").read_text(encoding="utf-8")
        script = (ROOT / "porownywarka.js").read_text(encoding="utf-8")
        data = json.loads((ROOT / "porownania.json").read_text(encoding="utf-8"))
        self.assertIn('href="porownywarka.html"', self.html)
        self.assertIn('id="comparisonSort"', page)
        self.assertIn('modelCode', json.dumps(data))
        self.assertIn('ean', json.dumps(data))
        self.assertIn('shipping', json.dumps(data))
        self.assertIn('availability', json.dumps(data))
        self.assertIn('checkedAt', json.dumps(data))
        self.assertIn('offer.url', script)
        self.assertIn('at - bt', script)
        self.assertIn('allowedHosts', script)
        for product in data["products"]:
            self.assertTrue(product.get("modelCode"))
            self.assertTrue(product.get("ean"))
            self.assertGreaterEqual(len(product.get("offers", [])), 2)
            for offer in product["offers"]:
                self.assertTrue(offer.get("url", "").startswith("https://"))
                self.assertTrue(offer.get("checkedAt"))
                self.assertIsInstance(offer.get("price"), (int, float))

    def test_product_images_have_verified_sources_and_fallback(self):
        self.assertIn("verifiedProductImages", self.app)
        self.assertIn("cdn.newtime.ua/upload/2025-09/navushniki-apple-airpods-pro-3_2400.webp", self.app)
        self.assertIn("Samsung Galaxy Buds3 Pro", self.app)
        self.assertIn('grid.addEventListener("error"', self.app)
        self.assertIn("product-image-fallback", self.app)
        self.assertIn(".product-image{", (ROOT / "style.css").read_text(encoding="utf-8"))

    def test_product_image_error_handler_is_registered_once(self):
        self.assertEqual(self.app.count('grid.addEventListener("error"'), 1)
        self.assertIn("Zdjęcie chwilowo niedostępne", self.app)

    def test_has_search_engine_metadata(self):
        names = {item.get("name") for item in self.parser.meta}
        properties = {item.get("property") for item in self.parser.meta}
        self.assertIn("description", names)
        self.assertIn("robots", names)
        self.assertIn("og:title", properties)

    def test_affiliate_and_search_links_use_shared_ceneo_tracking(self):
        exact_airpods_url = "https://www.ceneo.pl/199946527#cid=52090&crid=818405&pid=31443"
        self.assertIn('productUrl:"' + exact_airpods_url + '"', self.app)
        self.assertIn('const AIRPODS_5_CENEO_URL = CENEO_CREATIVE_URLS["tanievo-001"];', self.app)
        self.assertIn('const CENEO_DEFAULT_TRACKING = CENEO_CAMPAIGN + "&crid=818403&" + CENEO_PUBLISHER;', self.app)
        self.assertIn('"tanievo-001": "https://www.ceneo.pl/199946527#cid=52090&crid=818405&pid=31443"', self.app)
        self.assertIn('„Tanievo – produkt 001” (pierwsza pozycja) -> crid 818404', self.app)
        self.assertIn('url.hash = CENEO_DEFAULT_TRACKING;', self.app)
        self.assertIn('getCeneoUrl(product)', self.app)
        self.assertIn('getAmazonUrl(product)', self.app)
        self.assertIn('rel="nofollow noopener noreferrer"', self.app)
        self.assertIn('rel="sponsored nofollow noopener noreferrer"', self.app)
        offers = json.loads((ROOT / "amazon-offers.json").read_text(encoding="utf-8"))
        from urllib.parse import urlparse, parse_qs
        for offer in offers["offers"]:
            if offer.get("linkType") == "comparison":
                for key in ("productUrl", "ceneoUrl"):
                    if offer.get(key, "").startswith("https://www.ceneo.pl/"):
                        expected_fragment = (
                            "crid=819307&pid=31443"
                            if offer.get("id") == "tanievo-139"
                            else "cid=52090&crid=818403&pid=31443"
                        )
                        self.assertEqual(urlparse(offer[key]).fragment, expected_fragment)
            else:
                parsed = urlparse(offer["productUrl"])
                self.assertEqual(parsed.scheme, "https")
                self.assertEqual(parsed.hostname, "www.amazon.pl")
                self.assertEqual(parse_qs(parsed.query).get("tag"), ["tanievo-21"])

    def test_ceneo_search_links_receive_shared_tracking_without_changing_search_paths(self):
        self.assertIn('url.hash = CENEO_DEFAULT_TRACKING;', self.app)
        self.assertIn('function withCeneoTracking(candidate)', self.app)
        self.assertIn('url.hash = CENEO_DEFAULT_TRACKING;', self.app)
        self.assertIn('product.linkType = "search";', self.app)
        self.assertIn('if (!product.productUrl && product.linkType !== "paused")', self.app)

    def test_comparison_renderer_escapes_catalog_text(self):
        script = (ROOT / "porownywarka.js").read_text(encoding="utf-8")
        self.assertIn("const escapeHTML", script)
        self.assertIn("escapeHTML(product.name)", script)
        self.assertIn("escapeHTML(offer.store)", script)

    def test_price_sources_and_check_dates_are_rendered(self):
        self.assertIn("product.priceSource", self.app)
        self.assertIn("product.priceCheckedAt", self.app)
        self.assertIn("Cena orientacyjna", self.app)

    def test_discovery_catalog_is_not_mislabeled_as_affiliate(self):
        discovery_ids = re.findall(r'\["tanievo-(\d{3})"', self.app)
        discovery_ids = [value for value in discovery_ids if 11 <= int(value) <= 50]
        self.assertEqual(discovery_ids, [f"{number:03d}" for number in range(11, 51)])
        self.assertIn('linkType:"search"', self.app)

    def test_category_tiles_do_not_inherit_parent_category_counts(self):
        self.assertIn("function getLiveDirectCategoryCount(tile)", self.app)
        self.assertIn('countLabel.textContent=directCount===null?"Przeglądaj"', self.app)
        self.assertIn('directCount.toLocaleString("pl-PL")+" wpisów"', self.app)

    def test_category_tiles_map_to_live_catalog_categories(self):
        # Tiles use user-friendly labels; aliases must map them to manifest categories.
        expected_mappings = [
            '"Telewizory i RTV":["Elektronika"]',
            '"Rowery":["Sport i outdoor"]',
            '"Uroda i stylizacja":["Uroda"]',
            '"Miksery i blendery":["AGD"]',
            '"Oleje i płyny samochodowe":["Motoryzacja"]',
            '"Warsztat i majsterkowanie":["Narzędzia"]',
            '"Modelarstwo":["Zabawki"]',
            '"Komputery i akcesoria":["Elektronika"]',
            '"Kamery i monitoring":["Elektronika"]',
            '"Ogrzewanie domu":["Dom"]',
        ]
        for mapping in expected_mappings:
            with self.subTest(mapping=mapping):
                self.assertIn(mapping, self.app)

    def test_awin_catalog_accepts_all_nonempty_approved_merchants(self):
        self.assertIn('return typeof item.merchant==="string"&&item.merchant.trim().length>0;', self.app)
        self.assertNotIn('item.merchant.trim()==="AliExpress PL"', self.app)

    def test_awin_catalog_deduplicates_only_with_strong_product_identity(self):
        self.assertIn('function liveProductFingerprint(item)', self.app)
        self.assertIn('if(normalizeProductIdentityText(item.modelCode))keys.push("fingerprint:"+fingerprint)', self.app)
        self.assertIn('if(ean)keys.push("ean:"+ean)', self.app)
        self.assertIn('keys.push("id:"+id)', self.app)
        self.assertIn('normalizeProductIdentityText(product.modelCode)?liveByFingerprint.get', self.app)
        self.assertIn('if(product.price<existing.price)', self.app)
        self.assertIn('function normalizeEan(value)', self.app)
        self.assertIn('normalizeProductIdentityText(item?.variant)', self.app)

    def test_live_catalog_loader_is_wired_but_api_is_not_enabled(self):
        self.assertEqual(self.app.splitlines().count("loadLiveCatalog();"), 1)
        self.assertIn("categoryFiles", self.app)
        self.assertIn("loadLiveCategoryNames", self.app)
        self.assertIn("Pobierz kolejną porcję produktów", self.app)
        self.assertIn("Wybierz kategorię", self.app)
        self.assertIn('CENEO_API_PUBLICATION_APPROVED', (ROOT / "scripts" / "update_ceneo.py").read_text(encoding="utf-8"))

    def test_privacy_policy_is_linked(self):
        self.assertIn("polityka-prywatnosci.html", self.html)
        self.assertTrue((ROOT / "polityka-prywatnosci.html").is_file())

    def test_privacy_policy_lists_all_networks_measured_by_goatcounter(self):
        privacy = (ROOT / "polityka-prywatnosci.html").read_text(encoding="utf-8")
        for network in ("Awin", "webePartners", "TMlead", "Amazon PartnerNet", "Ceneo"):
            with self.subTest(network=network):
                self.assertIn(network, privacy)
        self.assertIn("bez identyfikatora sesji", privacy)

    def test_all_public_pages_have_content_security_policy(self):
        pages = sorted(path.name for path in ROOT.glob("*.html"))
        for filename in pages:
            with self.subTest(page=filename):
                content = (ROOT / filename).read_text(encoding="utf-8")
                self.assertIn('http-equiv="Content-Security-Policy"', content)
                self.assertIn("object-src 'none'", content)
                self.assertIn('name="referrer"', content)

    def test_external_new_tab_links_use_noopener(self):
        for filename in sorted(path.name for path in ROOT.glob("*.html")):
            parser = SiteParser()
            parser.feed((ROOT / filename).read_text(encoding="utf-8"))
            for link in parser.links:
                if link.get("target") == "_blank":
                    with self.subTest(page=filename, href=link.get("href")):
                        rel = set(link.get("rel", "").split())
                        self.assertIn("noopener", rel)
                        self.assertIn("noreferrer", rel) if link.get("href", "").startswith("http") else None

    def test_new_category_tiles_have_searchable_catalog_entries(self):
        expected = {
            "Oświetlenie samochodowe": ["tanievo-073", "tanievo-074"],
            "Elektronarzędzia": ["tanievo-075", "tanievo-076", "tanievo-077"],
            "Ogrzewanie domu": ["tanievo-078", "tanievo-079", "tanievo-080"],
        }
        for category, product_ids in expected.items():
            with self.subTest(category=category):
                self.assertIn(f'data-category-jump="{category}"', self.html)
                for product_id in product_ids:
                    self.assertIn(f'"{product_id}"', self.app)
                self.assertIn(f'"{category}"', self.app)
        self.assertIn('Wyszukaj w Ceneo', self.app)


    def test_metal_detector_and_battery_categories_have_searchable_products(self):
        expected = {
            "Wykrywacze metali": ["tanievo-081", "tanievo-082", "tanievo-083"],
            "Akcesoria do wykrywaczy": ["tanievo-084", "tanievo-085"],
            "Ładowarki i zasilacze": ["tanievo-086", "tanievo-087"],
            "Akumulatory AA i AAA": ["tanievo-088", "tanievo-089", "tanievo-090"],
        }
        for category, product_ids in expected.items():
            with self.subTest(category=category):
                self.assertIn(f'data-category-jump="{category}"', self.html)
                for product_id in product_ids:
                    self.assertIn(f'"{product_id}"', self.app)
                self.assertIn(f'"{category}"', self.app)
        self.assertIn('Wyszukaj w Ceneo', self.app)




    def test_flashlight_18650_and_toy_categories_have_searchable_products(self):
        expected = {
            "Latarki LED": ["tanievo-091", "tanievo-092", "tanievo-093", "tanievo-094"],
            "Akumulatory 18650": ["tanievo-095", "tanievo-096", "tanievo-097"],
            "Zabawki": ["tanievo-099", "tanievo-100", "tanievo-101", "tanievo-102", "tanievo-103"],
        }
        for category, product_ids in expected.items():
            with self.subTest(category=category):
                self.assertIn(f'data-category-jump="{category}"', self.html)
                for product_id in product_ids:
                    self.assertIn(f'"{product_id}"', self.app)
                self.assertIn(f'"{category}"', self.app)
        self.assertIn('Wyszukaj w Ceneo', self.app)


    def test_beauty_and_mixer_categories_have_searchable_products(self):
        expected = {
            "Uroda i stylizacja": ["tanievo-104", "tanievo-105", "tanievo-106", "tanievo-107", "tanievo-108", "tanievo-109"],
            "Miksery i blendery": ["tanievo-110", "tanievo-111", "tanievo-112", "tanievo-113", "tanievo-114", "tanievo-115"],
        }
        for category, product_ids in expected.items():
            with self.subTest(category=category):
                self.assertIn(f'data-category-jump="{category}"', self.html)
                for product_id in product_ids:
                    self.assertIn(f'"{product_id}"', self.app)
                self.assertIn(f'"{category}"', self.app)
        self.assertIn('Wyszukaj w Ceneo', self.app)


    def test_motor_oils_workshop_and_model_car_categories_have_searchable_products(self):
        expected = {
            "Oleje i płyny samochodowe": [f"tanievo-{number}" for number in range(133, 140)],
            "Warsztat i majsterkowanie": [f"tanievo-{number}" for number in range(140, 147)],
            "Modele i samochodziki": [f"tanievo-{number}" for number in range(147, 153)],
        }
        for category, product_ids in expected.items():
            with self.subTest(category=category):
                self.assertIn(f'data-category-jump="{category}"', self.html)
                for product_id in product_ids:
                    self.assertIn(f'"{product_id}"', self.app)
                self.assertIn(f'"{category}"', self.app)
        self.assertIn('Wyszukaj w Ceneo', self.app)

    def test_modeling_diy_electronics_and_diagnostics_categories(self):
        expected = {
            "Modelarstwo": [f"tanievo-{number}" for number in range(153, 161)],
            "Elektronika DIY": [f"tanievo-{number}" for number in range(161, 166)],
            "Pomiary i diagnostyka": [f"tanievo-{number}" for number in range(166, 172)],
        }
        for category, product_ids in expected.items():
            with self.subTest(category=category):
                self.assertIn(f'data-category-jump="{category}"', self.html)
                for product_id in product_ids:
                    self.assertIn(f'"{product_id}"', self.app)
                self.assertIn(f'"{category}"', self.app)
        self.assertIn('Wyszukaj w Ceneo', self.app)

    def test_cycling_and_skating_categories_have_searchable_products(self):
        expected = {
            "Rowery": ["tanievo-116", "tanievo-117", "tanievo-118", "tanievo-119", "tanievo-120", "tanievo-121"],
            "Rolki i wrotki": ["tanievo-122", "tanievo-123", "tanievo-124", "tanievo-125"],
            "Akcesoria rowerowe": ["tanievo-126", "tanievo-127", "tanievo-128", "tanievo-129", "tanievo-130", "tanievo-131", "tanievo-132"],
        }
        for category, product_ids in expected.items():
            with self.subTest(category=category):
                self.assertIn(f'data-category-jump="{category}"', self.html)
                for product_id in product_ids:
                    self.assertIn(f'"{product_id}"', self.app)
                self.assertIn(f'"{category}"', self.app)
        self.assertIn('Wyszukaj w Ceneo', self.app)

    def test_deal_of_day_card_renders_product_image_and_offer(self):
        script = (ROOT / "price-features.js").read_text(encoding="utf-8")
        self.assertIn("product.image", script)
        self.assertIn("deal-product", script)
        self.assertIn('loading="lazy"', script)
        self.assertIn("Sprawdź ofertę", script)
        self.assertIn(".deal-product img", (ROOT / "style.css").read_text(encoding="utf-8"))


    def test_ga4_consent_supports_withdrawal_and_consent_mode_v2(self):
        consent = (ROOT / "ga4-consent.js").read_text(encoding="utf-8")
        self.assertIn('window.gtag("consent", "default"', consent)
        self.assertIn('analytics_storage: "denied"', consent)
        self.assertIn('ad_storage: "denied"', consent)
        self.assertIn('ad_user_data: "denied"', consent)
        self.assertIn('ad_personalization: "denied"', consent)
        self.assertIn('updateGoogleConsent(false)', consent)
        self.assertIn('updateGoogleConsent(true)', consent)

    def test_ga4_uses_detected_network_for_affiliate_classification(self):
        consent = (ROOT / "ga4-consent.js").read_text(encoding="utf-8")
        self.assertIn('context.affiliate_network !== "direct"', consent)
        self.assertIn('host === "click.webeh1.com"', consent)
        self.assertIn('affiliateNetwork = "webe"', consent)
        self.assertIn('destination.searchParams.get("tag") === "tanievo-21"', consent)
        self.assertNotIn('host.includes("amazon.")', consent)

    def test_ga4_classifies_tracked_ceneo_links_as_affiliate(self):
        consent = (ROOT / "ga4-consent.js").read_text(encoding="utf-8")
        self.assertIn('tracking.has("cid") && tracking.has("pid")', consent)
        self.assertIn('affiliateNetwork = "ceneo"', consent)
        self.assertIn('const ceneoTracking =', consent)
        self.assertIn('rel.includes("sponsored") || ceneoTracking', consent)

    def test_catalog_manifest_count_is_labeled_as_records_not_products(self):
        self.assertIn('" rekordów katalogowych — wybierz kategorię, aby pobrać jej pozycje"', self.app)
        self.assertIn('" pozycji katalogowych"', self.app)

    def test_catalog_search_links_are_not_marked_as_affiliate(self):
        self.assertIn('rel="${product.linkType === "affiliate" ? "sponsored nofollow noopener noreferrer" : "nofollow noopener noreferrer"}"', self.app)

    def test_every_public_page_has_pageview_and_outbound_analytics(self):
        for filename in sorted(path.name for path in ROOT.glob("*.html")):
            content = (ROOT / filename).read_text(encoding="utf-8")
            with self.subTest(page=filename):
                self.assertIn('data-goatcounter="https://tanievo.goatcounter.com/count"', content)
                self.assertIn('src="/tanievo-analytics.js"', content)
                self.assertIn('src="/ga4-consent.js"', content)

    def test_goatcounter_classifies_supported_affiliate_networks(self):
        script = (ROOT / "tanievo-analytics.js").read_text(encoding="utf-8")
        for network in ("awin", "webe", "tmlead", "amazon", "ceneo"):
            with self.subTest(network=network):
                self.assertIn('"' + network + '"', script)
        self.assertIn('path: "/klik/" + network', script)
        self.assertIn('no_session: true', script)


    def test_catalog_status_message_uses_record_label(self):
        self.assertIn("rekordów katalogowych. Wybierz kategorię", self.app)

    def test_search_index_generator_normalizes_polish_names_and_tracks_shards(self):
        index = {}
        publish_catalog.add_search_index_entry(index, {
            "id": "prod-1", "name": "Żółty iPhone 16 Pro", "brand": "Apple",
            "merchant": "Sklep Łódź", "category": "Telefony",
        }, "category-phone-000.json")
        self.assertIn("zolty", index["zo"])
        self.assertIn("iphone", index["ip"])
        self.assertIn("telefony", index["te"])
        self.assertEqual(index["ip"]["iphone"], {"prod-1": "category-phone-000.json"})
        self.assertEqual(index["ip"]["iphone_16"], {"prod-1": "category-phone-000.json"})
        self.assertEqual(index["ip"]["iphone_16_pro"], {"prod-1": "category-phone-000.json"})

    def test_catalog_publisher_writes_search_index_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "products.json"
            catalog = root / "catalog"
            source.write_text(json.dumps({"fetchedAt": "2026-12-10T00:00:00Z", "items": [
                {"id": "1", "name": "Apple iPhone 16", "brand": "Apple", "merchant": "Sklep A", "category": "Telefony"},
                {"id": "2", "name": "Bosch wiertarka", "brand": "Bosch", "merchant": "Sklep B", "category": "Narzędzia"},
            ]}), encoding="utf-8")
            with patch.object(publish_catalog, "CATALOG_SOURCE", source), patch.object(publish_catalog, "CATALOG_DIR", catalog):
                self.assertEqual(publish_catalog.publish_catalog(), 2)
            manifest = json.loads((catalog / "manifest.json").read_text(encoding="utf-8"))
            search_manifest = json.loads((catalog / "search-index-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["count"], 2)
            self.assertEqual(manifest["searchIndex"], search_manifest)
            bucket = publish_catalog.search_index_bucket("iphone")
            phone_index_path = catalog / search_manifest["files"][f"ip:{bucket}"]
            phone_index = json.loads(phone_index_path.read_text(encoding="utf-8"))
            self.assertTrue(phone_index["iphone"]["1"].startswith("category-"))
            self.assertEqual(search_manifest["minPrefixLength"], 2)
            self.assertEqual(search_manifest["version"], 3)
            self.assertEqual(search_manifest["bucketCount"], 16)
            self.assertTrue(phone_index_path.name.endswith(f"-{bucket:02d}.json"))

if __name__ == "__main__":
    unittest.main()



class ComparisonFreshnessRegressionTests(unittest.TestCase):
    def test_stale_comparison_offers_are_visible_but_never_presented_as_current_prices(self):
        script = (ROOT / "porownywarka.js").read_text(encoding="utf-8")
        page = (ROOT / "porownywarka.html").read_text(encoding="utf-8")
        self.assertIn("const MAX_AGE_MS = 72 * 60 * 60 * 1000;", script)
        self.assertIn("const staleOffers = validOffers.filter(o => !isFresh(o, now));", script)
        self.assertIn("const currentOffers =", script)
        self.assertIn("Cena wymaga odświeżenia", script)
        self.assertIn("Nie pokazujemy starej ceny jako aktualnej", script)
        self.assertIn("Sprawdź aktualną cenę", script)
        self.assertIn("stale-offers", page)

    def test_acer_banner_does_not_publish_expired_december_codes(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("Sprawdź aktualne oferty Acer", html)
        for expired_code in ("RFB10", "MYSTERY", "WEEKEND5", "GPU10", "SAVE10"):
            with self.subTest(code=expired_code):
                self.assertNotIn(expired_code, html)
