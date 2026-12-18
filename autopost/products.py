"""Read the product list and keep track of what has been posted."""

import csv
import io
import json
import os
from datetime import datetime, timezone, timedelta

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_CSV = os.path.join(ROOT, "products.csv")
POSTED_JSON = os.path.join(ROOT, "data", "posted.json")
TAIPEI = timezone(timedelta(hours=8))

# Column names Emily can use in the sheet (Chinese or English).
COLUMNS = {
    "name": ["商品名稱", "name"],
    "product_url": ["商品網址", "product_url"],
    "affiliate_link": ["分潤連結", "affiliate_link"],
    "image_url": ["圖片網址", "image_url"],
    "notes": ["賣點", "notes"],
}


def _read_csv_text():
    url = os.environ.get("PRODUCTS_CSV_URL", "").strip()
    if url:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        r.encoding = "utf-8"
        return r.text
    with open(LOCAL_CSV, encoding="utf-8-sig") as f:
        return f.read()


def _get(row, key):
    for col in COLUMNS[key]:
        if col in row and row[col]:
            return row[col].strip()
    return ""


def load_products():
    """Return products that have every field the post needs."""
    rows = csv.DictReader(io.StringIO(_read_csv_text().lstrip("\ufeff")))
    products = []
    for row in rows:
        p = {k: _get(row, k) for k in COLUMNS}
        if p["name"] and p["affiliate_link"] and p["image_url"]:
            p["image_urls"] = p["image_url"].split()
            products.append(p)
    return products


def load_posted():
    if not os.path.exists(POSTED_JSON):
        return []
    with open(POSTED_JSON, encoding="utf-8") as f:
        return json.load(f)


def save_posted(posted):
    os.makedirs(os.path.dirname(POSTED_JSON), exist_ok=True)
    with open(POSTED_JSON, "w", encoding="utf-8") as f:
        json.dump(posted, f, ensure_ascii=False, indent=2)


def pick_next(products, posted):
    """Retry an unfinished post first, otherwise the first product not yet used.

    Returns (product, number, entry_index) or (None, None, None).
    """
    if posted and not posted[-1].get("ig_media_id"):
        last = posted[-1]
        for p in products:
            if p["affiliate_link"] == last["affiliate_link"]:
                return p, last["n"], len(posted) - 1
    used = {e["affiliate_link"] for e in posted if e.get("ig_media_id")}
    pending = {e["affiliate_link"] for e in posted if not e.get("ig_media_id")}
    for p in products:
        if p["affiliate_link"] not in used and p["affiliate_link"] not in pending:
            n = max([e["n"] for e in posted], default=0) + 1
            return p, n, None
    return None, None, None


def today():
    return datetime.now(TAIPEI).strftime("%Y-%m-%d")
