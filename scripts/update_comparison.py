#!/usr/bin/env python3
"""Build exact-model price comparisons from fresh, validated partner-feed records.

Only products sharing an EAN or a brand + manufacturer model code are grouped.
Prices older than 72 hours, future-dated records, invalid URLs and duplicate
offers from the same merchant are excluded.
"""
import hashlib
import json
import os
import re
import urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path

PRODUCTS = Path("products.json")
COMPARISONS = Path("porownania.json")
MAX_AGE = timedelta(hours=72)
BASE_ALLOWED_HOSTS = {"www.amazon.pl", "www.x-kom.pl", "ceneo.pl", "www.ceneo.pl"}


def normalize_ean(value):
    digits = re.sub(r"\D", "", str(value or ""))
    return digits if len(digits) in {8, 12, 13, 14} else ""


def normalize_code(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").casefold())


def allowed_product_hosts():
    configured = {
        host.strip().lower().rstrip(".")
        for host in os.environ.get("AWIN_ALLOWED_PRODUCT_HOSTS", "").split(",")
        if host.strip()
    }
    return BASE_ALLOWED_HOSTS | configured


def safe_product_url(value, hosts):
    try:
        parsed = urllib.parse.urlsplit(str(value or "").strip())
        host = (parsed.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        if parsed.scheme != "https" or host not in hosts:
            return ""
        if parsed.username or parsed.password or parsed.port not in (None, 443):
            return ""
        return urllib.parse.urlunsplit(("https", host, parsed.path, parsed.query, parsed.fragment))
    except (TypeError, ValueError, UnicodeError):
        return ""


def parse_checked_at(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def identity_keys(item):
    """Return all strong identifiers so EAN and MPN-only feeds can cross-match."""
    keys = []
    ean = normalize_ean(item.get("ean") or item.get("gtin"))
    if ean:
        keys.append("ean:" + ean)
    brand = normalize_code(item.get("brand") or item.get("manufacturer"))
    model = normalize_code(item.get("modelCode") or item.get("mpn"))
    if brand and model:
        keys.append("model:" + brand + ":" + model)
    return keys


def identity_for(item):
    """Compatibility helper: prefer EAN, then exact brand + model."""
    keys = identity_keys(item)
    ean = normalize_ean(item.get("ean") or item.get("gtin"))
    return (keys[0] if keys else "", ean)


def build_comparisons(items, existing, hosts=None, now=None):
    now = now or datetime.now(timezone.utc)
    hosts = hosts or allowed_product_hosts()
    records = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        # Ceneo's LowestPrice is an aggregate minimum, not a merchant's own offer.
        if str(item.get("source") or "").casefold() == "ceneo":
            continue
        keys = identity_keys(item)
        if not keys:
            continue
        checked = parse_checked_at(item.get("updatedAt") or item.get("priceCheckedAt"))
        if checked is None or checked > now or now - checked > MAX_AGE:
            continue
        try:
            price = float(item.get("price"))
        except (TypeError, ValueError):
            continue
        url = safe_product_url(item.get("productUrl"), hosts)
        merchant = str(item.get("merchant") or item.get("store") or "").strip()
        if price <= 0 or not url or not merchant:
            continue
        records.append({
            "item": item, "keys": keys,
            "ean": normalize_ean(item.get("ean") or item.get("gtin")),
            "price": price, "url": url, "checked": checked, "merchant": merchant,
        })

    # Union records sharing a strong identifier. Conflicting non-empty EANs
    # are never merged, even if a feed reuses a model code incorrectly.
    parents = list(range(len(records)))
    group_eans = [{r["ean"]} if r["ean"] else set() for r in records]

    def find(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def union(left, right):
        left_root, right_root = find(left), find(right)
        if left_root == right_root:
            return
        combined = group_eans[left_root] | group_eans[right_root]
        if len(combined) > 1:
            return
        parents[right_root] = left_root
        group_eans[left_root] = combined

    owners = {}
    for index, record in enumerate(records):
        for key in record["keys"]:
            for previous in owners.get(key, []):
                union(index, previous)
            owners.setdefault(key, []).append(index)

    grouped = {}
    for index, record in enumerate(records):
        root = find(index)
        grouped.setdefault(root, []).append(record)

    generated = []
    for group_records in grouped.values():
        # Keep one offer per merchant; feed duplicates must not inflate a comparison.
        unique = {}
        for record in group_records:
            merchant_key = record["merchant"].casefold()
            if merchant_key not in unique or record["price"] < unique[merchant_key]["price"]:
                unique[merchant_key] = record
        offers = list(unique.values())
        if len(offers) < 2:
            continue
        offers.sort(key=lambda row: row["price"])
        first_record = offers[0]
        first = first_record["item"]
        brand = next((str(r["item"].get("brand") or r["item"].get("manufacturer") or "").strip()
                      for r in offers if r["item"].get("brand") or r["item"].get("manufacturer")), "")
        model_code = next((str(r["item"].get("modelCode") or r["item"].get("mpn") or "").strip()
                           for r in offers if r["item"].get("modelCode") or r["item"].get("mpn")), "")
        product_name = str(first.get("name") or next(
            (r["item"].get("name") for r in offers if r["item"].get("name")), ""
        )).strip()
        if not product_name:
            continue
        eans = {r["ean"] for r in offers if r["ean"]}
        ean = next(iter(eans)) if eans else ""
        preferred_identity = ("ean:" + ean) if ean else next(
            (key for r in offers for key in r["keys"] if key.startswith("model:")), ""
        )
        if not preferred_identity:
            continue
        product_id = "feed-" + hashlib.sha256(preferred_identity.encode("utf-8")).hexdigest()[:16]
        generated.append({
            "id": product_id,
            "name": product_name,
            "manufacturer": brand or "Nieustalony producent",
            "modelCode": model_code or "Identyfikacja po EAN",
            "ean": ean,
            "variant": str(first.get("variant") or ""),
            "offers": [{
                "store": record["merchant"],
                "price": round(record["price"], 2),
                "shipping": None,
                "availability": str(record["item"].get("availability") or "Sprawdź u sprzedawcy"),
                "condition": "Stan produktu potwierdź u sprzedawcy",
                "url": record["url"],
                "sourceUrl": record["url"],
                "checkedAt": record["checked"].isoformat(),
                "shippingNote": "Koszt dostawy niepotwierdzony",
                "affiliate": str(record["item"].get("linkType") or "").lower() == "affiliate"
                    or str(record["item"].get("source") or "").lower() in {"awin", "ceneo"},
            } for record in offers],
        })

    # Keep manually curated comparison entries; replace only feed-generated entries.
    curated = [
        item for item in (existing.get("products", []) if isinstance(existing, dict) else [])
        if isinstance(item, dict) and not str(item.get("id", "")).startswith("feed-")
    ]
    return {
        "schemaVersion": 1,
        "updatedAt": now.astimezone(timezone.utc).isoformat(),
        "currency": "PLN",
        "allowedHosts": sorted(hosts),
        "products": curated + sorted(generated, key=lambda item: item["name"].casefold()),
    }

def main():
    source = json.loads(PRODUCTS.read_text(encoding="utf-8"))
    existing = json.loads(COMPARISONS.read_text(encoding="utf-8")) if COMPARISONS.exists() else {}
    items = source.get("items", []) if isinstance(source, dict) else []
    result = build_comparisons(items, existing)
    COMPARISONS.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Porównywarka: dodano/odświeżono {sum(str(p.get('id', '')).startswith('feed-') for p in result['products'])} modeli z co najmniej dwiema świeżymi ofertami.")


if __name__ == "__main__":
    main()
