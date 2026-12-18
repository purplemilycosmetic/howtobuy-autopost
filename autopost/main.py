"""Daily run.

  python -m autopost.main prepare   pick product, write script, make video, update link page
  python -m autopost.main publish   wait for the video to be online, post the Reel
  python -m autopost.main refresh   print a refreshed Instagram token (used by the monthly workflow)
"""

import glob
import os
import sys
import time

import requests

from . import instagram, products, script_writer, site, video

ROOT = products.ROOT
MEDIA_DIR = os.path.join(ROOT, "docs", "media")
KEEP_VIDEOS = 14  # older videos are deleted from the repo after posting


def pages_base():
    base = os.environ.get("PAGES_BASE_URL", "").strip()
    if base:
        return base.rstrip("/")
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    return f"https://{owner.lower()}.github.io/{repo}"


def prepare():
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
    products.save_posted(posted)

    # Keep the repo small: delete old videos (Instagram keeps its own copy).
    vids = sorted(glob.glob(os.path.join(MEDIA_DIR, "*.mp4")))
    for old in vids[:-KEEP_VIDEOS]:
        os.remove(old)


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
