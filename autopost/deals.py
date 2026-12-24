"""Post the next ready-made deals image post from data/deals_queue.json.

Each queue item: {"images": ["deals/2026-12-18-costco.jpg", ...], "caption": "...", "title": "..."}
Images live under docs/ so GitHub Pages serves them (Instagram needs public JPEG URLs).

  python -m autopost.deals   post one item (used by .github/workflows/deals.yml)
"""

import datetime
import json
import os
import time

import requests

from . import instagram, products
from .main import pages_base, tell_workflow_posted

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


# GitHub sometimes drops scheduled runs, so deals.yml has a backup cron an hour
# after each slot. A scheduled run skips if a post already went out recently.
RECENT_MINUTES = 100


def _posted_recently(posted):
    if not posted or "posted_at" not in posted[-1]:
        return False
    last = datetime.datetime.fromisoformat(posted[-1]["posted_at"])
    age = datetime.datetime.now(datetime.timezone.utc) - last
    return age < datetime.timedelta(minutes=RECENT_MINUTES)


def run():
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and _posted_recently(_load(POSTED)):
        print("剛剛已經發過優惠圖文，這次備援排程不重複發。")
        return False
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
    posted.append({**item, "date": products.today(), "ig_media_id": media_id,
                   "posted_at": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    _save(QUEUE, queue)
    _save(POSTED, posted)
    tell_workflow_posted()
    story = instagram.share_story(urls[0], is_video=False)
    if story:
        posted[-1]["story_media_id"] = story
        _save(POSTED, posted)
    # Keep the repo small: once the post is live, delete its images from the repo.
    # Instagram keeps its own copy, and Emily's library on her PC keeps the original.
    for p in item["images"]:
        path = os.path.join(ROOT, "docs", p)
        if os.path.exists(path):
            os.remove(path)
            print("已刪除 repo 裡的圖片：", p)
    return True


if __name__ == "__main__":
    run()
