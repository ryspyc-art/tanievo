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


def identity_for(item):
    ean = normalize_ean(item.get("ean") or item.get("gtin"))
    if ean:
        return "ean:" + ean, ean
    brand = normalize_code(item.get("brand") or item.get("manufacturer"))
    model = normalize_code(item.get("modelCode") or item.get("mpn"))
    if brand and model:
        return "model:" + brand + ":" + model, ""
    return "", ""


def build_comparisons(items, existing, hosts=None, now=None):
    now = now or datetime.now(timezone.utc)
    hosts = hosts or allowed_product_hosts()
    grouped = {}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        # Ceneo's LowestPrice is an aggregate minimum, not a merchant's own offer.
        if str(item.get("source") or "").casefold() == "ceneo":
            continue
        identity, ean = identity_for(item)
        if not identity:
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
        group = grouped.setdefault(identity, {
            "identity": identity, "ean": ean, "items": [], "seen_merchants": set()
        })
        merchant_key = merchant.casefold()
        if merchant_key in group["seen_merchants"]:
            continue
        group["seen_merchants"].add(merchant_key)
        group["items"].append((item, price, url, checked, merchant))

    generated = []
    for identity, group in grouped.items():
        offers = group["items"]
        if len(offers) < 2:
            continue
        offers.sort(key=lambda row: row[1])
        first = offers[0][0]
        brand = str(first.get("brand") or first.get("manufacturer") or "").strip()
        model_code = str(first.get("modelCode") or first.get("mpn") or "").strip()
        product_name = str(first.get("name") or "").strip()
        if not product_name:
            continue
        product_id = "feed-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
        generated.append({
            "id": product_id,
            "name": product_name,
            "manufacturer": brand or "Nieustalony producent",
            "modelCode": model_code or "Identyfikacja po EAN",
            "ean": group["ean"] or str(first.get("ean") or ""),
            "variant": str(first.get("variant") or ""),
            "offers": [{
                "store": merchant,
                "price": round(price, 2),
                "shipping": None,
                "availability": str(item.get("availability") or "Sprawdź u sprzedawcy"),
                "condition": "Stan produktu potwierdź u sprzedawcy",
                "url": url,
                "sourceUrl": url,
                "checkedAt": checked.isoformat(),
                "shippingNote": "Koszt dostawy niepotwierdzony",
                "affiliate": str(item.get("linkType") or "").lower() == "affiliate"
                    or str(item.get("source") or "").lower() in {"awin", "ceneo"},
            } for item, price, url, checked, merchant in offers],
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
