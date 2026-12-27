import importlib.util
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "update_awin.py"
SPEC = importlib.util.spec_from_file_location("update_awin", MODULE_PATH)
awin = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(awin)


class AwinImporterTests(unittest.TestCase):
    def test_reads_common_feed_column_names(self):
        self.assertEqual(awin.first({"product_name": "Laptop", "price": "99"}, "product_name"), "Laptop")

    def test_maps_electronics_category(self):
        self.assertEqual(awin.category_for("computer accessories"), "Akcesoria komputerowe")

    def test_maps_acer_monitor_category(self):
        self.assertEqual(awin.category_for("Monitors"), "Monitory")

    def test_maps_acer_desktop_category(self):
        self.assertEqual(awin.category_for("Desktops"), "Komputery stacjonarne")

    def test_specific_product_title_overrides_generic_feed_category(self):
        self.assertEqual(awin.category_for("computer accessories", "Acer Basic X1328Wi Projector"), "Projektory")
        self.assertEqual(awin.category_for("computer accessories", "PackardBell The Dot Bass, Słuchawki Audio Bluetooth"), "Audio")
        self.assertEqual(awin.category_for("computer accessories", "Podstawka na notebooka ze stacją dokującą"), "Akcesoria komputerowe")
        self.assertEqual(awin.category_for("computer accessories", "Kontroler do gier dla smartfonów"), "Gaming")

    def test_filters_service_and_warranty_skus(self):
        self.assertTrue(awin.is_non_product_offer("4 lata serwisu gwarancyjnego Carry-in"))
        self.assertTrue(awin.is_non_product_offer("Extended warranty service plan"))
        self.assertFalse(awin.is_non_product_offer("Acer Nitro gaming laptop"))

    def test_maps_sport_category(self):
        self.assertEqual(awin.category_for("trekking backpack"), "Sport i outdoor")

    def test_maps_polish_automotive_category(self):
        self.assertEqual(awin.category_for("Motoryzacja oraz części i akcesoria"), "Motoryzacja")

    def test_maps_polish_appliances_category(self):
        self.assertEqual(awin.category_for("Sprzęt AGD, odkurzacze"), "AGD")

    def test_maps_polish_lighting_category(self):
        self.assertEqual(awin.category_for("Światła i oświetlenie, lampy LED"), "Oświetlenie")

    def test_url_requires_exact_allowlisted_https_host(self):
        hosts = {"feed.example"}
        self.assertEqual(awin.validated_https_url("https://feed.example/catalog.csv", hosts), "https://feed.example/catalog.csv")
        self.assertEqual(awin.validated_https_url("https://feed.example.evil.test/catalog.csv", hosts), "")
        self.assertEqual(awin.validated_https_url("https://feed.example@evil.test/catalog.csv", hosts), "")
        self.assertEqual(awin.validated_https_url("http://feed.example/catalog.csv", hosts), "")
        self.assertEqual(awin.validated_https_url("https://feed.example:8443/catalog.csv", hosts), "")

    def test_image_validator_rejects_generic_placeholders(self):
        hosts = {"images.example"}
        self.assertEqual(
            awin.validated_image_url("https://images.example/media/productno_selection", hosts),
            "",
        )
        self.assertEqual(
            awin.validated_image_url("https://images.example/img/placeholder.png", hosts),
            "",
        )
        self.assertEqual(
            awin.validated_image_url("https://images.example/img/product-123.png", hosts),
            "https://images.example/img/product-123.png",
        )
        self.assertEqual(
            awin.validated_image_url(
                "https://images2.productserve.com/?url=ssl%3Astatic.example%2Fproductno_selection",
                {"images2.productserve.com"},
            ),
            "",
        )
        self.assertEqual(
            awin.validated_image_url("https://evil.example/img/product-123.png", hosts),
            "",
        )

    def test_parse_feed_list_keeps_only_active_standard_feeds(self):
        raw = (
            "Advertiser Name,Membership Status,Datafeed Format,Awin Feed ID,URL\n"
            "Acer PL,active,Awin,1,https://productdata.awin.com/feed/acer.csv\n"
            "AliExpress PL,active,Awin,2,https://productdata.awin.com/feed/aliexpress.csv\n"
            "Samsung PL,active,Awin,3,https://productdata.awin.com/feed/samsung.csv\n"
            "Proshop - PL,active,Awin,4,https://productdata.awin.com/feed/proshop.csv\n"
            "Sony PL,active,Awin,5,https://productdata.awin.com/feed/sony.csv\n"
            "Aerium PL,active,Awin,6,https://productdata.awin.com/feed/aerium.csv\n"
            "MSI PL,pending,Awin,7,https://productdata.awin.com/feed/msi.csv\n"
            "Google Shop,active,Google,8,https://productdata.awin.com/feed/google.csv\n"
            "Evil Shop,active,Awin,9,https://evil.example/feed.csv\n"
            "Acer PL,active,Awin,1,https://productdata.awin.com/feed/acer.csv\n"
        ).encode("utf-8")
        feeds = awin.parse_feed_list(raw)
        self.assertEqual(
            [feed["advertiser"] for feed in feeds],
            ["Acer PL", "AliExpress PL", "Samsung PL", "Proshop - PL", "Sony PL", "Aerium PL"],
        )
        self.assertEqual(len(feeds), 6)

    def test_empty_advertiser_allowlist_uses_electronics_default(self):
        self.assertEqual(
            awin.allowed_advertiser_names(""),
            {"acer pl", "aliexpress pl", "samsung pl", "proshop - pl", "msi pl", "sony pl", "aerium pl"},
        )
        self.assertEqual(
            awin.allowed_advertiser_names("  "),
            {"acer pl", "aliexpress pl", "samsung pl", "proshop - pl", "msi pl", "sony pl", "aerium pl"},
        )

    def test_feed_list_can_restrict_import_to_approved_advertiser_names(self):
        raw = (
            "Advertiser Name,Membership Status,Datafeed Format,Awin Feed ID,URL\n"
            "Acer PL,active,Awin,1,https://productdata.awin.com/feed/acer.csv\n"
            "AliExpress PL,active,Awin,2,https://productdata.awin.com/feed/aliexpress.csv\n"
            "Oponytanio PL,active,Awin,3,https://productdata.awin.com/feed/tyres.csv\n"
        ).encode("utf-8")
        feeds = awin.parse_feed_list(raw, {"acer pl", "aliexpress pl"})
        self.assertEqual([feed["advertiser"] for feed in feeds], ["Acer PL", "AliExpress PL"])

    def test_imports_multiple_active_feeds_without_overwriting_same_product_id(self):
        import json

        feed_list = (
            "Advertiser Name,Membership Status,Datafeed Format,Awin Feed ID,URL\n"
            "Sklep A,active,Awin,1,https://productdata.awin.com/feed/a.csv\n"
            "Sklep B,active,Awin,2,https://productdata.awin.com/feed/b.csv\n"
        ).encode("utf-8")
        header = "product_name,search_price,currency,aw_deep_link,merchant_name,aw_product_id,ean,mpn,brand_name\n"
        feed_a = (header + "Laptop testowy,100,PLN,https://shop.example/a,Sklep A,sku-1,5901234123457,ABC-123,Marka\n").encode("utf-8")
        feed_b = (header + "Laptop testowy,95,PLN,https://shop.example/b,Sklep B,sku-1,5901234123457,ABC-123,Marka\n").encode("utf-8")
        responses = {
            "https://ui.awin.com/feedlist.csv": feed_list,
            "https://productdata.awin.com/feed/a.csv": feed_a,
            "https://productdata.awin.com/feed/b.csv": feed_b,
        }

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "products.json"
            previous = Path.cwd()
            try:
                os.chdir(directory)
                env = {
                    "AWIN_FEED_LIST_URL": "https://ui.awin.com/feedlist.csv",
                    "AWIN_FEED_ADVERTISER_NAMES": "Sklep A,Sklep B",
                    "AWIN_ALLOWED_PRODUCT_HOSTS": "shop.example",
                }
                with patch.object(awin, "OUT", output), patch.dict(os.environ, env), \
                     patch.object(awin, "fetch_feed", side_effect=lambda url: responses[url]):
                    self.assertEqual(awin.main(), 0)
                payload = json.loads(output.read_text(encoding="utf-8"))
                self.assertEqual(payload["count"], 2)
                self.assertEqual({item["merchant"] for item in payload["items"]}, {"Sklep A", "Sklep B"})
                self.assertEqual(len({item["id"] for item in payload["items"]}), 2)
            finally:
                os.chdir(previous)

    def test_converts_supported_foreign_currency_to_pln_and_prefers_product_image(self):
        import json

        csv_data = (
            "product_name,search_price,search_price_currency,aw_deep_link,merchant_name,aw_product_id,ean,mpn,brand_name,aw_image_url,merchant_image_url\n"
            "Laptop USD,100,USD,https://shop.example/laptop,Sklep Test,123,5901234123457,ABC-123,Marka Test,https://images2.productserve.com/product.jpg,https://images2.productserve.com/logo.jpg\n"
        )

        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, *args):
                return csv_data.encode("utf-8")

        class FakeOpener:
            def open(self, request, timeout):
                return FakeResponse()

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "products.json"
            env = {
                "AWIN_FEED_URL": "https://feed.example/catalog.csv",
                "AWIN_FEED_ALLOWED_HOSTS": "feed.example",
                "AWIN_ALLOWED_PRODUCT_HOSTS": "shop.example",
                "AWIN_ALLOWED_IMAGE_HOSTS": "",
                "AWIN_FEED_ADVERTISER_NAMES": "Sklep Test",
            }
            with patch.object(awin, "OUT", output):
                with patch.dict(os.environ, env):
                    with patch.object(awin.urllib.request, "build_opener", return_value=FakeOpener()):
                        with patch.object(awin, "load_pln_rates", return_value=({"USD": 0.25}, "2026-12-27")):
                            self.assertEqual(awin.main(), 0)

            item = json.loads(output.read_text(encoding="utf-8"))["items"][0]
            self.assertEqual(item["price"], 400.0)
            self.assertEqual(item["currency"], "PLN")
            self.assertEqual(item["originalPrice"], 100.0)
            self.assertEqual(item["originalCurrency"], "USD")
            self.assertEqual(item["fxDate"], "2026-12-27")
            self.assertEqual(item["image"], "https://images2.productserve.com/product.jpg")
            self.assertEqual(item["modelCode"], "ABC-123")

    def test_unknown_currency_is_not_mistaken_for_pln(self):
        import json

        csv_data = (
            "product_name,search_price,currency,deep_link,merchant_name,product_id\n"
            "Produkt bez waluty,100,XYZ,https://shop.example/item,Sklep Test,123\n"
        )

        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, *args):
                return csv_data.encode("utf-8")

        class FakeOpener:
            def open(self, request, timeout):
                return FakeResponse()

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "products.json"
            env = {
                "AWIN_FEED_URL": "https://feed.example/catalog.csv",
                "AWIN_FEED_ALLOWED_HOSTS": "feed.example",
                "AWIN_ALLOWED_PRODUCT_HOSTS": "shop.example",
                "AWIN_FEED_ADVERTISER_NAMES": "Sklep Test",
            }
            with patch.object(awin, "OUT", output):
                with patch.dict(os.environ, env):
                    with patch.object(awin.urllib.request, "build_opener", return_value=FakeOpener()):
                        self.assertEqual(awin.main(), 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertFalse(any(item.get("name") == "Produkt bez waluty" for item in payload.get("items", [])))

    def test_imports_valid_pln_feed_and_writes_catalog(self):
        csv_data = (
            "product_name,price,currency,deep_link,merchant_name,product_id,ean,mpn,brand_name,product_variant\n"
            "Laptop testowy,2499.99,PLN,https://shop.example/laptop,Sklep Test,123,5901234123457,ABC-123,Marka Test,16 GB RAM\n"
        )

        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, *args):
                return csv_data.encode("utf-8")

        class FakeOpener:
            def open(self, request, timeout):
                return FakeResponse()

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "products.json"
            env = {
                "AWIN_FEED_URL": "https://feed.example/catalog.csv",
                "AWIN_FEED_ALLOWED_HOSTS": "feed.example",
                "AWIN_ALLOWED_PRODUCT_HOSTS": "shop.example",
                "AWIN_ALLOWED_IMAGE_HOSTS": "images.example",
                "AWIN_FEED_ADVERTISER_NAMES": "Sklep Test",
            }
            with patch.object(awin, "OUT", output), patch.dict(os.environ, env), \
                 patch.object(awin.urllib.request, "build_opener", return_value=FakeOpener()):
                self.assertEqual(awin.main(), 0)

            import json
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["count"], 1)
            self.assertEqual(payload["items"][0]["name"], "Laptop testowy")
            self.assertEqual(payload["items"][0]["price"], 2499.99)
            self.assertEqual(payload["items"][0]["source"], "Awin")
            self.assertEqual(payload["items"][0]["ean"], "5901234123457")
            self.assertEqual(payload["items"][0]["modelCode"], "ABC-123")
            self.assertEqual(payload["items"][0]["brand"], "Marka Test")
            self.assertEqual(payload["items"][0]["variant"], "16 GB RAM")

    def test_import_removes_legacy_service_skus_from_published_catalog(self):
        import json
        from datetime import datetime, timezone

        csv_data = (
            "product_name,search_price,currency,aw_deep_link,merchant_name,aw_product_id\n"
            "Nowy produkt,199,PLN,https://shop.example/new,Sklep Test,123\n"
        )

        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, *args):
                return csv_data.encode("utf-8")

        class FakeOpener:
            def open(self, request, timeout):
                return FakeResponse()

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "data" / "catalog"
            catalog.mkdir(parents=True)
            now = datetime.now(timezone.utc).isoformat()
            items = [
                {"id": "legacy-service", "name": "4 lata serwisu gwarancyjnego", "category": "Akcesoria komputerowe",
                 "source": "Awin", "updatedAt": now, "productUrl": "https://shop.example/service"},
                {"id": "keep-product", "name": "Acer Nitro Myszka Gamingowa II", "category": "Akcesoria komputerowe",
                 "merchant": "Sklep Test", "source": "Awin", "updatedAt": now, "productUrl": "https://shop.example/mouse"},
            ]
            (catalog / "products-000.json").write_text(json.dumps({"items": items}), encoding="utf-8")
            (catalog / "manifest.json").write_text(
                json.dumps({"files": [{"file": "products-000.json"}]}), encoding="utf-8"
            )
            output = root / "products.json"
            previous = Path.cwd()
            try:
                os.chdir(root)
                env = {
                    "AWIN_FEED_URL": "https://feed.example/catalog.csv",
                    "AWIN_FEED_ALLOWED_HOSTS": "feed.example",
                    "AWIN_ALLOWED_PRODUCT_HOSTS": "shop.example",
                    "AWIN_FEED_ADVERTISER_NAMES": "Sklep Test",
                }
                with patch.object(awin, "OUT", output), patch.dict(os.environ, env), \
                     patch.object(awin.urllib.request, "build_opener", return_value=FakeOpener()):
                    self.assertEqual(awin.main(), 0)
                payload = json.loads(output.read_text(encoding="utf-8"))
                names = {item["name"] for item in payload["items"]}
                self.assertIn("Acer Nitro Myszka Gamingowa II", names)
                self.assertIn("Nowy produkt", names)
                self.assertFalse(any("gwarancyjnego" in name for name in names))
            finally:
                os.chdir(previous)

    def test_single_feed_cannot_bypass_advertiser_allowlist(self):
        import json

        csv_data = (
            "product_name,search_price,currency,aw_deep_link,merchant_name,aw_product_id\n"
            "Laptop spoza listy,999,PLN,https://shop.example/laptop,Obcy sklep,999\n"
            "Laptop zatwierdzony,1999,PLN,https://shop.example/approved,Sklep Test,123\n"
        )

        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, *args):
                return csv_data.encode("utf-8")

        class FakeOpener:
            def open(self, request, timeout):
                return FakeResponse()

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "products.json"
            env = {
                "AWIN_FEED_URL": "https://feed.example/catalog.csv",
                "AWIN_FEED_ALLOWED_HOSTS": "feed.example",
                "AWIN_ALLOWED_PRODUCT_HOSTS": "shop.example",
                "AWIN_FEED_ADVERTISER_NAMES": "Sklep Test",
            }
            with patch.object(awin, "OUT", output), patch.dict(os.environ, env), \
                 patch.object(awin.urllib.request, "build_opener", return_value=FakeOpener()):
                self.assertEqual(awin.main(), 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual([item["merchant"] for item in payload["items"]], ["Sklep Test"])
            self.assertEqual([item["name"] for item in payload["items"]], ["Laptop zatwierdzony"])

    def test_product_link_from_unapproved_host_is_skipped(self):
        csv_data = (
            "product_name,search_price,currency,aw_deep_link,merchant_name,aw_product_id\n"
            "Podejrzany produkt,10,PLN,https://evil.example/item,Sklep Test,123\n"
        )

        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, *args):
                return csv_data.encode("utf-8")

        class FakeOpener:
            def open(self, request, timeout):
                return FakeResponse()

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "products.json"
            env = {
                "AWIN_FEED_URL": "https://feed.example/catalog.csv",
                "AWIN_FEED_ALLOWED_HOSTS": "feed.example",
                "AWIN_ALLOWED_PRODUCT_HOSTS": "shop.example",
            }
            previous = Path.cwd()
            try:
                os.chdir(directory)
                with patch.object(awin, "OUT", output), patch.dict(os.environ, env), \
                     patch.object(awin.urllib.request, "build_opener", return_value=FakeOpener()):
                    with self.assertRaises(RuntimeError):
                        awin.main()
                self.assertFalse(output.exists())
            finally:
                os.chdir(previous)


    def test_restores_published_catalog_when_feed_has_no_valid_offers(self):
        import json

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "data" / "catalog"
            catalog.mkdir(parents=True)
            (catalog / "products-000.json").write_text(
                json.dumps({"items": [{"id": "existing-1", "name": "Existing product"}]}),
                encoding="utf-8",
            )
            (catalog / "manifest.json").write_text(
                json.dumps({"files": [{"file": "products-000.json"}]}),
                encoding="utf-8",
            )
            output = root / "products.json"
            previous = Path.cwd()
            try:
                os.chdir(root)
                with patch.object(awin, "OUT", output):
                    self.assertTrue(awin.restore_published_catalog())
                payload = json.loads(output.read_text(encoding="utf-8"))
                self.assertEqual(payload["count"], 1)
                self.assertEqual(payload["items"][0]["id"], "existing-1")
            finally:
                os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
