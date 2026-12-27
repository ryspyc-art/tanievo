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

def validated_image_url(value, hosts):
    """Reject known generic feed placeholders while retaining the HTTPS host allowlist."""
    safe_url = validated_https_url(value, hosts)
    if not safe_url:
        return ""
    normalized_url = urllib.parse.unquote(safe_url).casefold()
    placeholder_markers = (
        "productno_selection", "no_selection", "no-image", "no_image",
        "placeholder", "default-image", "default_image",
    )
    return "" if any(marker in normalized_url for marker in placeholder_markers) else safe_url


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


MAX_FEEDS = 200
SUPPORTED_FX_CURRENCIES = {"USD", "CNY", "EUR", "GBP"}
FX_API_URL = "https://api.frankfurter.app/latest?from=PLN&to=CNY,EUR,GBP,USD"
FEED_LIST_HOSTS = {"productdata.awin.com", "ui.awin.com"}
PRODUCT_FEED_HOSTS = {"productdata.awin.com"}


def csv_reader(raw):
    text = raw.decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return csv.DictReader(io.StringIO(text), dialect=dialect)


def allowed_advertiser_names(value):
    """Return a safe default advertiser allowlist when no repository variable is set."""
    configured = str(value or "").strip() or (
        "Acer PL,AliExpress PL,Samsung PL,Proshop - PL,MSI PL,Sony PL,Aerium PL"
    )
    return {name.strip().casefold() for name in configured.split(",") if name.strip()}


def parse_feed_list(raw, allowed_advertisers=None):
    """Parse active standard Awin CSV feeds, optionally restricting advertiser names."""

    entries = []
    seen = set()
    for row in csv_reader(raw):
        membership = first(row, "membership status", "partnership status").casefold()
        if membership and membership not in {"active", "joined"}:
            continue
        feed_format = first(row, "datafeed format", "format").casefold()
        if feed_format and feed_format not in {"awin", "legacy"}:
            continue
        advertiser = first(row, "advertiser name", "advertiser", "merchant name")
        if allowed_advertisers and advertiser.casefold() not in allowed_advertisers:
            continue
        url = validated_https_url(first(row, "url", "feed_url", "download_url"), PRODUCT_FEED_HOSTS)
        if not url or url in seen:
            continue
        seen.add(url)
        entries.append({
            "url": url,
            "advertiser": advertiser,
            "feed_id": first(row, "awin feed id", "feed id", "id"),
        })
        if len(entries) >= MAX_FEEDS:
            break
    return entries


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


def load_pln_rates():
    """Fetch dated market rates where each rate is foreign currency per 1 PLN."""
    request = urllib.request.Request(
        FX_API_URL,
        headers={"User-Agent": "TanievoCatalog/1.1", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        payload = json.loads(response.read(256 * 1024).decode("utf-8"))
    rate_date = datetime.strptime(str(payload.get("date", "")), "%Y-%m-%d").date()
    today = datetime.now(timezone.utc).date()
    if rate_date > today or (today - rate_date).days > 7:
        raise RuntimeError("Kursy walut są nieaktualne.")
    rates = payload.get("rates", {})
    return {
        currency: float(rate)
        for currency, rate in rates.items()
        if currency in SUPPORTED_FX_CURRENCIES and float(rate) > 0
    }, rate_date.isoformat()


def main():
    feed_list_url = os.environ.get("AWIN_FEED_LIST_URL", "").strip()
    single_feed_url = os.environ.get("AWIN_FEED_URL", "").strip()

    if not feed_list_url and not single_feed_url:
        print("Brak AWIN_FEED_LIST_URL i AWIN_FEED_URL — zachowuję ostatni opublikowany katalog.")
        restore_published_catalog()
        return 0

    product_hosts = allowed_hosts("AWIN_ALLOWED_PRODUCT_HOSTS")
    image_hosts = allowed_hosts("AWIN_ALLOWED_IMAGE_HOSTS") | {"ae-pic-a1.aliexpress-media.com", "static2-ecemea.acer.com", "images2.productserve.com"}
    if not product_hosts:
        raise RuntimeError("Brak AWIN_ALLOWED_PRODUCT_HOSTS — import produktów jest zablokowany.")

    # Keep the publisher's stated electronics/technology focus by default.
    # The repository variable can explicitly extend this exact-name allowlist.
    allowed_advertisers = allowed_advertiser_names(
        os.environ.get("AWIN_FEED_ADVERTISER_NAMES", "")
    )

    feed_entries = []
    if feed_list_url:
        safe_list_url = validated_https_url(feed_list_url, FEED_LIST_HOSTS)
        if not safe_list_url:
            raise RuntimeError("Adres listy feedów Awin nie przeszedł walidacji HTTPS.")
        try:
            feed_entries = parse_feed_list(fetch_feed(safe_list_url), allowed_advertisers)
        except Exception as exc:
            print(f"OSTRZEŻENIE: Lista feedów Awin niedostępna ({type(exc).__name__}).", file=sys.stderr)
        if not feed_entries:
            print("Lista feedów Awin nie zawiera poprawnych standardowych feedów CSV.", file=sys.stderr)

    if not feed_entries and single_feed_url:
        safe_single_url = validated_https_url(single_feed_url, allowed_hosts("AWIN_FEED_ALLOWED_HOSTS"))
        if safe_single_url:
            feed_entries = [{"url": safe_single_url, "advertiser": "", "feed_id": "single"}]
        else:
            raise RuntimeError("Adres pojedynczego feedu Awin nie przeszedł walidacji.")

    if not feed_entries:
        print("Nie udało się ustalić żadnego feedu Awin; zachowuję ostatni katalog.", file=sys.stderr)
        restore_published_catalog()
        return 0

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
                            existing_merchant = str(item.get("merchant") or "").strip()
                            if existing_merchant.casefold() not in allowed_advertisers:
                                continue
                            if is_non_product_offer(item.get("name"), item.get("category")):
                                continue
                            safe_existing_url = validated_https_url(item.get("productUrl", ""), product_hosts)
                            if not safe_existing_url:
                                continue
                            item["productUrl"] = safe_existing_url
                            item["image"] = validated_image_url(item.get("image", ""), image_hosts) if image_hosts else ""
                        existing[str(item.get("id"))] = item
                except (TypeError, ValueError):
                    continue
        except (ValueError, AttributeError, OSError):
            pass

    added = 0
    failed_feeds = 0
    image_source_count = 0
    image_host_counts = {}
    image_accepted_count = 0
    fx_rates = None
    fx_date = ""
    converted_count = 0
    now = datetime.now(timezone.utc).isoformat()

    for feed_entry in feed_entries:
        try:
            raw = fetch_feed(feed_entry["url"])
        except Exception as exc:
            failed_feeds += 1
            label = feed_entry.get("advertiser") or feed_entry.get("feed_id") or "feed"
            print(f"Awin: pominięto feed {label} ({type(exc).__name__}).", file=sys.stderr)
            continue

        reader = csv_reader(raw)
        feed_added = 0
        row_count = 0
        currency_counts = {}
        price_field_counts = {}
        link_field_counts = {}
        for row in reader:
            row_count += 1
            row_keys = {str(key).strip().lower() for key in row if key}
            currency_value = first(row, "currency", "currency_code", "price_currency", "search_price_currency", "price_currency_code").upper() or "(brak)"
            currency_counts[currency_value] = currency_counts.get(currency_value, 0) + 1
            for field in ("search_price", "price", "product_price", "rrp_price"):
                if field in row_keys:
                    price_field_counts[field] = price_field_counts.get(field, 0) + 1
            for field in ("aw_deep_link", "deep_link", "product_url", "producturl", "url"):
                if field in row_keys:
                    link_field_counts[field] = link_field_counts.get(field, 0) + 1
            name = first(row, "product_name", "productname", "name", "title")
            price_raw = first(row, "search_price", "price", "product_price", "rrp_price")
            currency = first(row, "currency", "currency_code", "price_currency", "search_price_currency", "price_currency_code").upper()
            raw_url = first(row, "aw_deep_link", "deep_link", "product_url", "producturl", "url")
            url = validated_https_url(raw_url, product_hosts)
            merchant = first(row, "merchant_name", "advertiser_name", "merchant", "advertiser") or feed_entry.get("advertiser", "")
            # Apply the same exact advertiser allowlist to single-feed and feed-list imports.
            if not merchant or merchant.casefold() not in allowed_advertisers:
                continue
            # Prefer product-specific image fields; merchant_image_url may be a logo.
            raw_image = first(row, "aw_image_url", "product_image_url", "image_url", "image", "merchant_image_url")
            if raw_image:
                image_source_count += 1
                try:
                    image_host = (urllib.parse.urlsplit(raw_image).hostname or "").lower().rstrip(".")
                except ValueError:
                    image_host = ""
                if image_host:
                    image_host_counts[image_host] = image_host_counts.get(image_host, 0) + 1
            image = validated_image_url(raw_image, image_hosts) if image_hosts else ""
            if image:
                image_accepted_count += 1
            category_raw = first(row, "merchant_category", "category_name", "category", "category_name_path")
            product_id = first(row, "aw_product_id", "product_id", "id", "ean")
            ean = first(row, "ean", "gtin", "product_ean", "product_gtin", "barcode", "upc")
            model_code = first(row, "mpn", "product_mpn", "manufacturer_part_number", "manufacturer part number", "model_number", "product_model", "product_model_number", "model")
            brand = first(row, "brand_name", "product_brand", "brand", "manufacturer")
            variant = first(row, "product_variant", "variant", "colour", "color", "size")
            try:
                normalized_price = (
                    price_raw.replace("\u00a0", "").replace(" ", "")
                    .replace("PLN", "").replace("USD", "").replace("CNY", "")
                    .replace("EUR", "").replace("GBP", "").replace("$", "")
                    .replace("€", "").replace("¥", "").replace(",", ".")
                )
                original_price = float(normalized_price)
            except (AttributeError, ValueError):
                continue
            if not name or original_price <= 0 or not url or not merchant:
                continue
            if currency == "PLN":
                price = original_price
                fx_rate_to_pln = 1.0
            elif currency in SUPPORTED_FX_CURRENCIES:
                if fx_rates is None:
                    try:
                        fx_rates, fx_date = load_pln_rates()
                    except Exception as exc:
                        fx_rates = {}
                        print(f"Awin: nie pobrano kursów walut ({type(exc).__name__}); pomijam ceny inne niż PLN.", file=sys.stderr)
                foreign_per_pln = fx_rates.get(currency, 0)
                if not foreign_per_pln:
                    continue
                fx_rate_to_pln = 1.0 / foreign_per_pln
                price = original_price * fx_rate_to_pln
                converted_count += 1
            else:
                # Unknown currency is never silently interpreted as PLN.
                continue
            if is_non_product_offer(name, category_raw):
                continue
            if not product_id:
                product_id = hashlib.sha256((merchant + "|" + name + "|" + url).encode("utf-8")).hexdigest()[:20]

            key = "awin-" + product_id
            previous = existing.get(key)
            if previous and str(previous.get("merchant", "")).casefold() != merchant.casefold():
                key = "awin-" + hashlib.sha256((merchant.casefold() + "|" + product_id).encode("utf-8")).hexdigest()[:20]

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
            if currency != "PLN":
                existing[key]["originalPrice"] = round(original_price, 4)
                existing[key]["originalCurrency"] = currency
                existing[key]["fxRateToPLN"] = round(fx_rate_to_pln, 8)
                existing[key]["fxDate"] = fx_date
            if ean:
                existing[key]["ean"] = ean
            if model_code:
                existing[key]["modelCode"] = model_code
            if brand:
                existing[key]["brand"] = brand
            if variant:
                existing[key]["variant"] = variant
            added += 1
            feed_added += 1

        if feed_added == 0:
            label = feed_entry.get("advertiser") or feed_entry.get("feed_id") or "feed"
            print(
                f"Awin: feed {label} — 0/{row_count} ofert przyjętych; "
                f"waluty: {json.dumps(currency_counts, ensure_ascii=False, sort_keys=True)}; "
                f"kolumny cen: {json.dumps(price_field_counts, ensure_ascii=False, sort_keys=True)}; "
                f"kolumny linków: {json.dumps(link_field_counts, ensure_ascii=False, sort_keys=True)}."
            )

    if not added and not existing:
        print("Żaden feed Awin nie dostarczył poprawnych ofert; przywracam ostatni katalog.", file=sys.stderr)
        if restore_published_catalog():
            return 0
        raise RuntimeError("Feedy Awin nie zawierają poprawnych ofert, a katalogu archiwalnego nie można odtworzyć.")

    output = {
        "source": " + ".join(sorted({item.get("source", "Partner") for item in existing.values()})),
        "fetchedAt": now,
        "count": len(existing),
        "items": list(existing.values()),
    }
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Feed Awin: przetworzono {len(feed_entries)} feedów; dodano/zaktualizowano {added} produktów; łącznie {len(existing)}; błędne feedy: {failed_feeds}; przeliczone waluty: {converted_count}.")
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
