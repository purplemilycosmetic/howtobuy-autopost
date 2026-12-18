"""Post the next ready-made deals image post from data/deals_queue.json.

Each queue item: {"images": ["deals/2026-12-18-costco.jpg", ...], "caption": "...", "title": "..."}
Images live under docs/ so GitHub Pages serves them (Instagram needs public JPEG URLs).

  python -m autopost.deals   post one item (used by .github/workflows/deals.yml)
"""

import json
import os
import time

import requests

from . import instagram, products
from .main import pages_base

ROOT = products.ROOT
QUEUE = os.path.join(ROOT, "data", "deals_queue.json")
POSTED = os.path.join(ROOT, "data", "deals_posted.json")


def _load(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _save(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _wait_online(url):
    for _ in range(60):
        try:
            if requests.head(url, timeout=20, allow_redirects=True).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(10)
    raise RuntimeError(f"圖片網址一直打不開：{url}")


def run():
    queue = _load(QUEUE)
    if not queue:
        print("::warning::優惠圖文佇列是空的，這次不發。")
        return False
    item = queue[0]
    urls = [f"{pages_base()}/{p}" for p in item["images"]]
    for u in urls:
        _wait_online(u)
    media_id = instagram.publish_images(urls, item["caption"])
    queue.pop(0)
    posted = _load(POSTED)
    posted.append({**item, "date": products.today(), "ig_media_id": media_id})
    _save(QUEUE, queue)
    _save(POSTED, posted)
    return True


if __name__ == "__main__":
    run()
