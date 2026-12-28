"""Daily run.

  python -m autopost.main prepare   pick product, write script, make video, update link page
  python -m autopost.main publish   wait for the video to be online, post the Reel
  python -m autopost.main refresh   print a refreshed Instagram token (used by the monthly workflow)
"""

import datetime
import glob
import json
import os
import sys
import time

import requests

from . import instagram, products, script_writer, site, video

ROOT = products.ROOT
MEDIA_DIR = os.path.join(ROOT, "docs", "media")


def pages_base():
    base = os.environ.get("PAGES_BASE_URL", "").strip()
    if base:
        return base.rstrip("/")
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    return f"https://{owner.lower()}.github.io/{repo}"


def tell_workflow_posted():
    """Lets the workflow run its Threads step only when this run really posted to Instagram."""
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
        f.write("posted=true\n")


QUEUE_JSON = os.path.join(ROOT, "data", "queue.json")


def _from_queue(posted):
    """Use a ready-made video (e.g. made in Gemini) queued in data/queue.json.

    Each queue item: {"video": "media/x.mp4", "caption": "...", "name": "...",
    "affiliate_link": "...", "image_url": "..."}. Returns True if one was taken.
    """
    if not os.path.exists(QUEUE_JSON):
        return False
    with open(QUEUE_JSON, encoding="utf-8") as f:
        queue = json.load(f)
    if not queue:
        return False
    if queue[0].get("not_before", "") > products.today():
        print("下一支排在", queue[0]["not_before"], "，今天不發。")
        return False
    item = queue.pop(0)
    n = max([e["n"] for e in posted], default=0) + 1
    entry = {
        "n": n,
        "name": item.get("name", ""),
        "product_url": item.get("product_url", ""),
        "affiliate_link": item.get("affiliate_link", ""),
        "image_url": item.get("image_url", ""),
        "date": products.today(),
        "video": item["video"],
        "caption": item["caption"].replace("{n}", str(n)),
        "ig_media_id": None,
    }
    posted.append(entry)
    products.save_posted(posted)
    with open(QUEUE_JSON, "w", encoding="utf-8") as f:
        json.dump(queue, f, ensure_ascii=False, indent=2)
    site.build_site([e for e in posted if e.get("affiliate_link")])
    print(f"從佇列發片：第 {n} 號 {entry['name']}")
    return True


# Emily 2026-12-24: 紫然 posts once every 2 to 3 days, not 3 times a day.
# A scheduled run skips if a Reel went out within this many minutes, which also
# covers GitHub starting a run late after a manual catch-up already posted.
RECENT_MINUTES = 36 * 60


def _posted_recently(posted):
    if not posted or not posted[-1].get("posted_at"):
        return False
    last = datetime.datetime.fromisoformat(posted[-1]["posted_at"])
    age = datetime.datetime.now(datetime.timezone.utc) - last
    return age < datetime.timedelta(minutes=RECENT_MINUTES)


def prepare():
    posted = products.load_posted()
    if posted and not posted[-1].get("ig_media_id"):
        print("上次沒發成功，重試同一支")
        return True
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and _posted_recently(posted):
        print("上一支 Reel 發出還不到 36 小時，這次排程不發。")
        return False
    if _from_queue(posted):
        return True
    # Emily 2026-12-22: Reels no longer feature products, so an empty queue posts nothing.
    if os.path.exists(QUEUE_JSON):
        print("::warning::影片佇列是空的，這次不發。")
        return False
    items = products.load_products()
    posted = products.load_posted()
    product, n, idx = products.pick_next(items, posted)
    if not product:
        print("::warning::商品清單沒有新的商品了，請在試算表加商品。今天不發文。")
        return False

    print(f"今天的商品：第 {n} 號 {product['name']}")
    script = script_writer.write_script(product)
    caption = script_writer.build_caption(script, n)
    os.makedirs(MEDIA_DIR, exist_ok=True)
    fname = f"{products.today()}-{n}.mp4"
    out = os.path.join(MEDIA_DIR, fname)
    seconds = video.make_video(product, script, n, out)
    print(f"影片完成：{fname}，{seconds:.1f} 秒")

    entry = {
        "n": n,
        "name": product["name"],
        "product_url": product["product_url"],
        "affiliate_link": product["affiliate_link"],
        "image_url": product["image_urls"][0],
        "date": products.today(),
        "video": f"media/{fname}",
        "caption": caption,
        "ig_media_id": None,
    }
    if idx is None:
        posted.append(entry)
    else:
        posted[idx] = entry
    products.save_posted(posted)
    site.build_site(posted)
    return True


def _wait_online(url, size):
    for _ in range(60):  # up to ~10 minutes for GitHub Pages to deploy
        try:
            r = requests.head(url, timeout=20, allow_redirects=True)
            if r.status_code == 200 and int(r.headers.get("Content-Length", size)) == size:
                return
        except requests.RequestException:
            pass
        time.sleep(10)
    raise RuntimeError(f"影片網址一直打不開：{url}")


def publish():
    posted = products.load_posted()
    if not posted or posted[-1].get("ig_media_id"):
        print("沒有要發的影片")
        return
    entry = posted[-1]
    url = f"{pages_base()}/{entry['video']}"
    _wait_online(url, os.path.getsize(os.path.join(ROOT, "docs", entry["video"])))
    print("影片網址：", url)
    entry["ig_media_id"] = instagram.publish_reel(url, entry["caption"])
    entry["posted_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    products.save_posted(posted)
    tell_workflow_posted()
    entry["story_media_id"] = instagram.share_story(url, is_video=True)
    products.save_posted(posted)

    # Keep the repo small: once the Reel is live, delete its video from the repo.
    # Instagram keeps its own copy, and Emily's library on her PC keeps the original.
    path = os.path.join(ROOT, "docs", entry["video"])
    if os.path.exists(path):
        os.remove(path)
        print("已刪除 repo 裡的影片：", entry["video"])


def refresh():
    data = instagram.refresh_token(os.environ["IG_TOKEN"])
    print(f"::add-mask::{data['access_token']}")
    with open(os.environ["TOKEN_FILE"], "w") as f:
        f.write(data["access_token"])
    print("新權杖有效秒數：", data.get("expires_in"))


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step == "prepare":
        ok = prepare()
        with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as f:
            f.write(f"ready={'true' if ok else 'false'}\n")
    elif step == "publish":
        publish()
    elif step == "refresh":
        refresh()
    else:
        print(__doc__)
        sys.exit(2)
