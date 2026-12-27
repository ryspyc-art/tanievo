import unittest
from datetime import datetime, timezone, timedelta
from scripts.update_comparison import build_comparisons


class ComparisonBuilderTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)

    def offer(self, merchant, price, **extra):
        item = {
            "name": "Laptop Test 15",
            "brand": "Marka",
            "modelCode": "ABC-123",
            "ean": "5901234123457",
            "merchant": merchant,
            "price": price,
            "productUrl": "https://shop.example/product",
            "updatedAt": self.now.isoformat(),
            "source": "Awin",
        }
        item.update(extra)
        return item

    def test_only_exact_identity_with_two_distinct_merchants_is_compared(self):
        items = [
            self.offer("Sklep A", 1000),
            self.offer("Sklep B", 950),
            self.offer("Sklep C", 1100, ean="5901234123464"),
        ]
        result = build_comparisons(items, {}, {"shop.example"}, self.now)
        generated = [p for p in result["products"] if p["id"].startswith("feed-")]
        self.assertEqual(len(generated), 1)
        self.assertEqual([o["store"] for o in generated[0]["offers"]], ["Sklep B", "Sklep A"])

    def test_model_only_offer_matches_same_product_with_ean(self):
        items = [
            self.offer("Sklep A", 1000),
            self.offer("Sklep B", 950, ean="", gtin="", modelCode="ABC 123"),
        ]
        result = build_comparisons(items, {}, {"shop.example"}, self.now)
        generated = [p for p in result["products"] if p["id"].startswith("feed-")]
        self.assertEqual(len(generated), 1)
        self.assertEqual({o["store"] for o in generated[0]["offers"]}, {"Sklep A", "Sklep B"})
        self.assertEqual(generated[0]["ean"], "5901234123457")

    def test_conflicting_eans_are_not_merged_by_reused_model_code(self):
        items = [
            self.offer("Sklep A", 1000, ean="5901234123457"),
            self.offer("Sklep B", 950, ean="5901234123464"),
        ]
        result = build_comparisons(items, {}, {"shop.example"}, self.now)
        self.assertFalse(any(p["id"].startswith("feed-") for p in result["products"]))

    def test_stale_future_invalid_price_and_untrusted_url_are_excluded(self):
        items = [
            self.offer("Fresh A", 100),
            self.offer("Fresh B", 110),
            self.offer("Old", 90, updatedAt=(self.now - timedelta(hours=73)).isoformat()),
            self.offer("Future", 80, updatedAt=(self.now + timedelta(hours=1)).isoformat()),
            self.offer("Bad URL", 70, productUrl="http://shop.example/item"),
            self.offer("Bad host", 60, productUrl="https://evil.example/item"),
            self.offer("Bad price", 0),
        ]
        result = build_comparisons(items, {}, {"shop.example"}, self.now)
        offers = result["products"][0]["offers"]
        self.assertEqual({o["store"] for o in offers}, {"Fresh A", "Fresh B"})

    def test_ceneo_aggregate_lowest_price_is_not_treated_as_a_store(self):
        items = [
            self.offer("Sklep A", 100),
            self.offer("Ceneo — porównanie ofert", 90, source="Ceneo"),
        ]
        result = build_comparisons(items, {}, {"shop.example"}, self.now)
        self.assertFalse(any(p["id"].startswith("feed-") for p in result["products"]))

    def test_duplicate_merchant_does_not_create_false_comparison(self):
        items = [self.offer("Sklep A", 100), self.offer("sklep a", 90)]
        result = build_comparisons(items, {}, {"shop.example"}, self.now)
        self.assertFalse(any(p["id"].startswith("feed-") for p in result["products"]))

    def test_manual_entries_are_preserved(self):
        manual = {"id": "manual-1", "name": "Ręczny model"}
        result = build_comparisons([], {"products": [manual]}, {"shop.example"}, self.now)
        self.assertEqual(result["products"], [manual])


if __name__ == "__main__":
    unittest.main()
