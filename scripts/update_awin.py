#!/usr/bin/env python3
"""Optional Awin CSV importer with explicit HTTPS host allowlists.

All allowlists contain comma-separated exact hostnames, not URL prefixes.
Feed access is disabled unless AWIN_FEED_ALLOWED_HOSTS is configured.
Product links and image URLs are independently restricted.
"""
import csv
import gzip
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

OUT = Path("products.json")
MAX_FEED_BYTES = 25 * 1024 * 1024


def first(row, *keys):
    lowered = {str(k).strip().lower(): v for k, v in row.items() if k}
    for key in keys:
        value = lowered.get(key.lower())
        if value and str(value).strip():
            return str(value).strip()
    return ""


def category_for(value, product_name=""):
    """Classify by the actual product title before falling back to a broad feed category."""
    category = str(value or "").casefold()
    name = str(product_name or "").casefold()

    if any(term in name for term in ("etui", "pokrowiec", "podstawka", "stacja dokująca", "dock", "adapter", "mysz", "klawiatur", "futerał", "uchwyt", "akcesori")):
        return "Akcesoria komputerowe"

    specific = [
        ("Projektory", ("projektor", "projector")),
        ("Kamery i aparaty", ("aparat fotograficzny", "kamera cyfrowa", "kamera sportowa", "webcam", "web camera", "digital camera", "mirrorless", "dslr")),
        ("Drony", ("dron", "drone", "quadrocopter")),
        ("Telewizory", ("telewizor", "tv oled", "qled tv", "smart tv")),
        ("Monitory", ("monitor", "display")),
        ("Laptopy", ("laptop", "notebook", "chromebook", "komputer przenośny")),
        ("Komputery stacjonarne", ("desktop", "komputer stacjonarny", "pc tower", "minikomputer", "mini pc")),
        ("Gaming", ("kontroler do gier", "gamepad", "gaming controller", "konsola", "console", "joystick")),
        ("Telefony", ("smartfon", "smartphone", "telefon komórk", "mobile phone")),
        ("Audio", ("słuchawk", "headphone", "earbud", "głośnik", "speaker", "soundbar", "audio")),
        ("Oświetlenie", ("światła i oświetlenie", "oświetlenie", "lampy", "żarówk", "latarki", "led strip", "led bulb")),
        ("Narzędzia", ("narzędzia", "wiertarka", "szlifierka", "drill", "sander", "tool set")),
        ("AGD", ("sprzęt agd", "odkurzacz", "ekspres do kawy", "czajnik", "blender", "mikser", "washing machine", "lodówka", "zmywarka")),
        ("Baterie i zasilanie", ("powerbank", "power bank", "bateria", "akumulator", "battery", "ładowarka", "charger", "ups")),
        ("Motoryzacja", ("motoryzacja", "samochod", "motocykl", "opon", "auto parts")),
        ("Sport i outdoor", ("sport i rozrywka", "jazda na rowerze", "wędkowanie", "fitness", "turyst", "outdoor", "trekking", "sport")),
        ("Zabawki", ("zabawki i hobby", "zabawki", "klocki", "modele i pojazdy")),
        ("Uroda", ("uroda i zdrowie", "pielęgnacja", "akcesoria kosmetyczne")),
        ("Dla zwierząt", ("sprzęt dla zwierząt", "artykuły dla zwierząt", "zwierzę", "pies", "kot")),
    ]
    for label, terms in specific:
        if any(term in name for term in terms):
            return label

    if any(x in category for x in ("motoryzacja", "samochod", "motocykl", "opon", "auto parts")):
        return "Motoryzacja"
    if any(x in category for x in ("desktop", "komputer stacjonarny", "pc tower")):
        return "Komputery stacjonarne"
    if any(x in category for x in ("laptop", "notebook", "chromebook", "komputer przenośny")):
        return "Laptopy"
    if any(x in category for x in ("monitor", "display", "wyświetlacz")):
        return "Monitory"
    if any(x in category for x in ("accessories", "peripherals", "akcesoria", "peryferia", "fotel gaming")):
        return "Akcesoria komputerowe"
    if any(x in category for x in ("elektronika użytkowa", "elektronika samochodowa", "komputer", "computer", "electronics", "elektronika")):
        return "Elektronika"
    if any(x in category for x in ("światła i oświetlenie", "oświetlenie", "lampy", "żarówk", "latarki")):
        return "Oświetlenie"
    if "sprzęt agd" in category or any(x in category for x in ("odkurzacz", "ekspres do kawy", "czajnik", "blender", "mikser")):
        return "AGD"
    if any(x in category for x in ("sport i rozrywka", "jazda na rowerze", "wędkowanie", "fitness", "turyst", "outdoor", "trekking", "sport")):
        return "Sport i outdoor"
    if any(x in category for x in ("zabawki i hobby", "zabawki", "klocki", "modele i pojazdy")):
        return "Zabawki"
    if any(x in category for x in ("uroda i zdrowie", "pielęgnacja", "akcesoria kosmetyczne")):
        return "Uroda"
    if any(x in category for x in ("sprzęt dla zwierząt", "artykuły dla zwierząt", "zwierzę", "pies", "kot")):
        return "Dla zwierząt"
    if any(x in category for x in ("narzędzia", "warsztat", "wiertarka", "szlifierka")):
        return "Narzędzia"
    if any(x in category for x in ("dom i ogród", "ulepszanie domu", "wyposażenie domu", "meble", "kuchnia", "łazienk")):
        return "Dom"
    return "Inne"


def is_non_product_offer(name, category=""):
    """Reject warranty, service, insurance and installation SKUs from shopping listings."""
    value = (str(name or "") + " " + str(category or "")).casefold()
    service_terms = (
        "gwarancj", "warranty", "serwis", "service plan", "care plus",
        "ubezpieczenie", "insurance", "instalacja", "installation",
        "montaż", "konfiguracja", "wsparcie techniczne", "technical support",
        "przedłużenie ochrony", "extended protection",
    )
    return any(term in value for term in service_terms)


def allowed_hosts(variable):
    return {
        item.strip().lower().rstrip(".")
        for item in os.environ.get(variable, "").split(",")
        if item.strip()
    }


def validated_https_url(value, hosts):
    """Return a normalized HTTPS URL only for an explicitly allowed exact host."""
    try:
        parsed = urllib.parse.urlsplit(str(value).strip())
        host = (parsed.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        if parsed.scheme.lower() != "https" or not host or host not in hosts:
            return ""
        if parsed.username is not None or parsed.password is not None:
            return ""
        if parsed.port not in (None, 443):
            return ""
        if not parsed.path.startswith("/"):
            return ""
        return urllib.parse.urlunsplit(("https", host, parsed.path, parsed.query, ""))
    except (TypeError, ValueError, UnicodeError):
        return ""


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject redirects so an approved feed host cannot redirect to an untrusted host."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("Feed Awin zwrócił przekierowanie; wymagany jest bezpośredni adres HTTPS.")


def fetch_feed(url):
    opener = urllib.request.build_opener(NoRedirectHandler())
    req = urllib.request.Request(url, headers={"User-Agent": "TanievoCatalog/1.1"})
    last_error = None
    for attempt in range(1, 4):
        try:
            with opener.open(req, timeout=90) as response:
                raw = response.read(MAX_FEED_BYTES + 1)
            if len(raw) > MAX_FEED_BYTES:
                raise RuntimeError("Feed Awin przekracza limit 25 MB.")
            if raw[:2] == bytes((31, 139)):
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
                    raw = compressed.read(250 * 1024 * 1024 + 1)
                if len(raw) > 250 * 1024 * 1024:
                    raise RuntimeError("Rozpakowany feed Awin przekracza limit 250 MB.")
            return raw
        except urllib.error.HTTPError as exc:
            last_error = exc
            print(f"Awin HTTP {exc.code} (próba {attempt}/3).", file=sys.stderr)
        except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
            last_error = exc
            print(f"Awin: {type(exc).__name__} (próba {attempt}/3).", file=sys.stderr)
        if attempt < 3:
            time.sleep(attempt * 3)
    raise RuntimeError(f"Pobranie feedu Awin nie powiodło się po 3 próbach: {type(last_error).__name__}")


def restore_published_catalog():
    """Recover the current catalog shards so a temporary feed outage doesn't erase products."""
    manifest_path = Path("data/catalog/manifest.json")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        items = []
        for entry in manifest.get("files", []):
            name = str(entry.get("file", ""))
            if not name or Path(name).name != name:
                continue
            shard = json.loads((manifest_path.parent / name).read_text(encoding="utf-8"))
            if isinstance(shard.get("items"), list):
                items.extend(item for item in shard["items"] if isinstance(item, dict))
        if items:
            now = datetime.now(timezone.utc).isoformat()
            OUT.write_text(json.dumps({"source": "Recovered catalog", "fetchedAt": now, "count": len(items), "items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"Zachowano dotychczasowy katalog: {len(items)} produktów z opublikowanych plików.")
            return True
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        print(f"Nie udało się odtworzyć katalogu z plików publikacyjnych: {type(exc).__name__}.", file=sys.stderr)
    print("Brak katalogu do odtworzenia; nie nadpisuję danych pustym katalogiem.", file=sys.stderr)
    return False


def main():
    feed_url = os.environ.get("AWIN_FEED_URL", "").strip()
    if not feed_url:
        print("Brak AWIN_FEED_URL — zachowuję ostatni opublikowany katalog.")
        restore_published_catalog()
        return 0

    feed_url = validated_https_url(feed_url, allowed_hosts("AWIN_FEED_ALLOWED_HOSTS"))
    if not feed_url:
        raise RuntimeError("Adres feedu Awin nie przeszedł walidacji. Ustaw AWIN_FEED_ALLOWED_HOSTS z dokładną nazwą hosta feedu.")

    product_hosts = allowed_hosts("AWIN_ALLOWED_PRODUCT_HOSTS")
    image_hosts = allowed_hosts("AWIN_ALLOWED_IMAGE_HOSTS")
    if not product_hosts:
        raise RuntimeError("Brak AWIN_ALLOWED_PRODUCT_HOSTS — import produktów jest zablokowany.")

    try:
        raw = fetch_feed(feed_url)
    except Exception as exc:
        print(f"OSTRZEŻENIE: Feed Awin chwilowo niedostępny ({type(exc).__name__}); zachowuję poprzedni katalog i kontynuuję workflow.", file=sys.stderr)
        restore_published_catalog()
        return 0
    text = raw.decode("utf-8-sig", errors="replace")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)

    # Seed the working catalog from the last published shards before merging fresh Awin offers.
    if not OUT.exists():
        restore_published_catalog()

    existing = {}
    if OUT.exists():
        try:
            payload = json.loads(OUT.read_text(encoding="utf-8"))
            cutoff = datetime.now(timezone.utc) - timedelta(hours=72)
            for item in payload.get("items", []):
                try:
                    updated = datetime.fromisoformat(str(item.get("updatedAt", "")).replace("Z", "+00:00"))
                    if updated.tzinfo is None:
                        updated = updated.replace(tzinfo=timezone.utc)
                    if updated >= cutoff:
                        if item.get("source") == "Awin":
                            # Also purge old service SKUs already present in published shards.
                            if is_non_product_offer(item.get("name"), item.get("category")):
                                continue
                            safe_existing_url = validated_https_url(item.get("productUrl", ""), allowed_hosts("AWIN_ALLOWED_PRODUCT_HOSTS"))
                            if not safe_existing_url:
                                continue
                            item["productUrl"] = safe_existing_url
                            image_hosts = allowed_hosts("AWIN_ALLOWED_IMAGE_HOSTS")
                            item["image"] = validated_https_url(item.get("image", ""), image_hosts) if image_hosts else ""
                        existing[str(item.get("id"))] = item
                except (TypeError, ValueError):
                    continue
        except (ValueError, AttributeError, OSError):
            pass

    added = 0
    image_source_count = 0
    image_host_counts = {}
    image_accepted_count = 0
    now = datetime.now(timezone.utc).isoformat()
    for row in reader:
        name = first(row, "product_name", "productname", "name", "title")
        price_raw = first(row, "search_price", "price", "product_price", "rrp_price")
        currency = first(row, "currency", "currency_code").upper()
        raw_url = first(row, "aw_deep_link", "product_url", "producturl", "url")
        url = validated_https_url(raw_url, product_hosts)
        merchant = first(row, "merchant_name", "advertiser_name", "merchant", "advertiser")
        raw_image = first(row, "merchant_image_url", "image_url", "image", "aw_image_url")
        if raw_image:
            image_source_count += 1
            try:
                image_host = (urllib.parse.urlsplit(raw_image).hostname or "").lower().rstrip(".")
            except ValueError:
                image_host = ""
            if image_host:
                image_host_counts[image_host] = image_host_counts.get(image_host, 0) + 1
        image = validated_https_url(raw_image, image_hosts) if image_hosts else ""
        if image:
            image_accepted_count += 1
        category_raw = first(row, "merchant_category", "category_name", "category", "category_name_path")
        product_id = first(row, "aw_product_id", "product_id", "id", "ean")
        ean = first(row, "ean", "gtin", "product_ean", "barcode")
        model_code = first(row, "mpn", "manufacturer_part_number", "manufacturer part number", "model_number", "model")
        brand = first(row, "brand_name", "brand", "manufacturer")
        variant = first(row, "product_variant", "variant", "colour", "color", "size")
        try:
            price = float(price_raw.replace("PLN", "").replace(" ", "").replace(",", "."))
        except ValueError:
            continue
        if not name or price <= 0 or currency != "PLN" or not url or not merchant:
            continue
        # Exclude non-product service/warranty SKUs from the public shopping catalog.
        if is_non_product_offer(name, category_raw):
            continue
        if not product_id:
            product_id = hashlib.sha256((merchant + "|" + name + "|" + url).encode("utf-8")).hexdigest()[:20]
        key = "awin-" + product_id
        existing[key] = {
            "id": key,
            "name": name,
            "category": category_for(category_raw, name),
            "price": round(price, 2),
            "currency": "PLN",
            "image": image,
            "productUrl": url,
            "merchant": merchant,
            "source": "Awin",
            "updatedAt": now,
            "availability": first(row, "stock_status", "availability") or "Sprawdź u sprzedawcy",
        }
        if ean:
            existing[key]["ean"] = ean
        if model_code:
            existing[key]["modelCode"] = model_code
        if brand:
            existing[key]["brand"] = brand
        if variant:
            existing[key]["variant"] = variant
        added += 1

    if not added and not existing:
        print(
            "Feed Awin nie dostarczył żadnej poprawnej oferty; "
            "przywracam ostatni opublikowany katalog zamiast tworzyć pusty.",
            file=sys.stderr,
        )
        if restore_published_catalog():
            return 0
        raise RuntimeError("Feed Awin nie zawiera poprawnych ofert, a katalogu archiwalnego nie można odtworzyć.")
    output = {
        "source": " + ".join(sorted({item.get("source", "Partner") for item in existing.values()})),
        "fetchedAt": now,
        "count": len(existing),
        "items": list(existing.values()),
    }
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Feed Awin: dodano/zaktualizowano {added} produktów; łącznie {len(existing)}.")
    print(
        f"Awin obrazy: {image_accepted_count}/{image_source_count} zaakceptowanych; "
        f"domeny źródłowe: {', '.join(f'{host} ({count})' for host, count in sorted(image_host_counts.items())) or 'brak'}."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        # RuntimeError messages in this importer are authored diagnostics and do not include feed URLs or API keys.
        detail = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        print("Błąd importu feedu Awin: " + detail, file=sys.stderr)
        raise SystemExit(1)
