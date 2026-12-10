#!/usr/bin/env python3
"""Publish large partner data as bounded static JSON shards for GitHub Pages."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path

CATALOG_SOURCE = Path("products.json")
HISTORY_SOURCE = Path("price-history.json")
CATALOG_DIR = Path("data/catalog")
HISTORY_DIR = Path("data/price-history")
CATALOG_CHUNK_SIZE = 1000
HISTORY_BUCKETS = 32

SEARCH_INDEX_MIN_PREFIX = 2
SEARCH_INDEX_MAX_PREFIX = 2
SEARCH_INDEX_BUCKETS = 16


def normalize_search_text(value):
    text = unicodedata.normalize("NFKD", str(value or "").lower().replace("ł", "l"))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.findall(r"[a-z0-9]+", text)


def add_search_index_entry(index, item, filename):
    """Map normalized full tokens to product IDs and their catalog shards."""
    fields = (item.get("name"), item.get("brand"), item.get("merchant"), item.get("store"), item.get("category"))
    tokens = set()
    for field in fields:
        words = normalize_search_text(field)
        tokens.update(words)
        for size in range(2, min(4, len(words)) + 1):
            tokens.update("_".join(words[start:start + size]) for start in range(len(words) - size + 1))
    for token in tokens:
        if len(token) < SEARCH_INDEX_MIN_PREFIX:
            continue
        prefix = token[:SEARCH_INDEX_MIN_PREFIX]
        index.setdefault(prefix, {}).setdefault(token, {})[str(item.get("id"))] = filename


def search_index_bucket(token):
    return sum(ord(char) for char in token) % SEARCH_INDEX_BUCKETS


def publish_search_index(index):
    clean_json_shards(CATALOG_DIR, "search-index")
    files = {}
    for prefix, entries in sorted(index.items()):
        buckets = {}
        for token, postings in entries.items():
            bucket = search_index_bucket(token)
            buckets.setdefault(bucket, {})[token] = postings
        for bucket, bucket_entries in sorted(buckets.items()):
            name = f"search-index-{prefix.encode('utf-8').hex()}-{bucket:02d}.json"
            write_json(CATALOG_DIR / name, {token: postings for token, postings in sorted(bucket_entries.items())})
            files[f"{prefix}:{bucket}"] = name
    manifest = {
        "version": 3,
        "minPrefixLength": SEARCH_INDEX_MIN_PREFIX,
        "maxPrefixLength": 0,
        "bucketCount": SEARCH_INDEX_BUCKETS,
        "files": files,
    }
    write_json(CATALOG_DIR / "search-index-manifest.json", manifest)
    return manifest


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def clean_json_shards(directory, prefix):
    directory.mkdir(parents=True, exist_ok=True)
    for path in directory.glob(prefix + "-*.json"):
        path.unlink()


def restore_published_catalog():
    """Recover products from published shards when the working file is absent/empty."""
    manifest_path = CATALOG_DIR / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries = manifest.get("files", [])
        if not isinstance(entries, list):
            return []
        restored = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("file", ""))
            if not name or Path(name).name != name:
                continue
            shard = json.loads((CATALOG_DIR / name).read_text(encoding="utf-8"))
            shard_items = shard.get("items", []) if isinstance(shard, dict) else []
            if isinstance(shard_items, list):
                restored.extend(item for item in shard_items if isinstance(item, dict) and item.get("id"))
        return restored
    except (OSError, ValueError, TypeError, AttributeError):
        return []


def publish_catalog():
    payload = read_json(CATALOG_SOURCE, {})
    items = payload.get("items", []) if isinstance(payload, dict) else []
    if not isinstance(items, list):
        raise RuntimeError("Nieprawidłowy format katalogu produktów.")
    items = [item for item in items if isinstance(item, dict) and item.get("id")]
    if not items:
        items = restore_published_catalog()
        if items:
            print(f"Brak nowego katalogu roboczego — odtworzono {len(items)} produktów z ostatniej publikacji.")
        else:
            raise RuntimeError("Katalog jest pusty, a poprzedniej publikacji nie można odtworzyć — publikacja została przerwana.")
    clean_json_shards(CATALOG_DIR, "products")
    for path in CATALOG_DIR.glob("category-*.json"):
        path.unlink()
    files = []
    categories = {}
    grouped = {}
    for item in items:
        category = str(item.get("category") or "Inne")
        categories[category] = categories.get(category, 0) + 1
        grouped.setdefault(category, []).append(item)
    category_files = {}
    search_index = {}
    for category, category_items in sorted(grouped.items()):
        category_key = hashlib.sha256(category.encode("utf-8")).hexdigest()[:10]
        category_files[category] = []
        for offset in range(0, len(category_items), CATALOG_CHUNK_SIZE):
            part = offset // CATALOG_CHUNK_SIZE
            name = f"category-{category_key}-{part:03d}.json"
            chunk = category_items[offset:offset + CATALOG_CHUNK_SIZE]
            write_json(CATALOG_DIR / name, {"items": chunk})
            for item in chunk:
                add_search_index_entry(search_index, item, name)
            entry = {"file": name, "count": len(chunk), "category": category}
            files.append(entry)
            category_files[category].append(entry)
    search_manifest = publish_search_index(search_index)
    manifest = {
        "version": 1,
        "searchIndex": search_manifest,
        "generatedAt": payload.get("fetchedAt"),
        "count": len(items),
        "chunkSize": CATALOG_CHUNK_SIZE,
        "files": files,
        "categories": categories,
        "categoryFiles": category_files,
    }
    write_json(CATALOG_DIR / "manifest.json", manifest)
    print(f"Katalog: {len(items)} produktów w {len(files)} plikach.")
    return len(items)


def publish_history():
    payload = read_json(HISTORY_SOURCE, {"version": 1, "products": {}})
    products = payload.get("products", {}) if isinstance(payload, dict) else {}
    if not isinstance(products, dict):
        products = {}
    buckets = [dict() for _ in range(HISTORY_BUCKETS)]
    for product_id, points in products.items():
        if not isinstance(points, list) or not points:
            continue
        index = int(hashlib.sha256(str(product_id).encode("utf-8")).hexdigest()[:8], 16) % HISTORY_BUCKETS
        buckets[index][str(product_id)] = points
    clean_json_shards(HISTORY_DIR, "history")
    files = []
    for index, bucket in enumerate(buckets):
        if not bucket:
            continue
        name = f"history-{index:02d}.json"
        write_json(HISTORY_DIR / name, {"products": bucket})
        files.append({"file": name, "count": len(bucket)})
    write_json(HISTORY_DIR / "manifest.json", {
        "version": 1,
        "updatedAt": payload.get("updatedAt"),
        "productCount": sum(len(bucket) for bucket in buckets),
        "files": files,
    })
    print(f"Historia cen: {sum(len(bucket) for bucket in buckets)} produktów w {len(files)} plikach.")


if __name__ == "__main__":
    publish_catalog()
    publish_history()
