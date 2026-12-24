"""Copy the post that just went live on Instagram to Threads.

  python -m autopost.threads daily    the Reel from data/posted.json
  python -m autopost.threads deals    the image post from data/deals_posted.json
  python -m autopost.threads refresh  write a refreshed token to TOKEN_FILE

Runs as its own workflow step after Instagram has confirmed the post, so nothing here can
stop or repeat the Instagram post. Each post is tried once: the result is written to its
"threads" field, and a failed one is never sent again (a lost reply could mean a duplicate).
"""

import json
import os
import re
import sys
import time
import unicodedata

import requests

from .main import ROOT, pages_base

API = "https://graph.threads.com/v1.0"
USERNAME = "howtobuy_ai"
TEXT_MAX = 500
POLL_SECONDS = 15
POLLS = 20  # 5 minutes
FILES = {"daily": "posted.json", "deals": "deals_posted.json"}


def _call(method, path, token, **params):
    """Errors never include the URL or parameters, because those hold the token."""
    try:
        send = requests.post if method == "POST" else requests.get
        body = {"data" if method == "POST" else "params": {**params, "access_token": token}}
        r = send(f"{API}/{path}", timeout=60, **body)
        data = r.json()
    except requests.RequestException as e:
        raise RuntimeError(f"連線失敗（{type(e).__name__}）") from None
    except ValueError:
        raise RuntimeError(f"回應異常（{r.status_code}）") from None
    if r.status_code >= 400 or "error" in data:
        err = data.get("error") or {}
        raise RuntimeError(f"Threads 錯誤 {r.status_code}：{err.get('error_user_msg') or err.get('message') or '不明'}")
    return data


def _size(ch):
    # Threads counts an emoji as its UTF-8 bytes and every other character as 1.
    return len(ch.encode()) if ord(ch) > 0xFFFF or unicodedata.category(ch) == "So" else 1


def to_threads_text(caption):
    """Return (text, topic). Threads shows only one topic per post, so the hashtag lines at the
    end of an Instagram caption are dropped and the first hashtag becomes the topic."""
    lines = caption.strip().splitlines()
    tags = []
    while lines and re.fullmatch(r"\s*(#\S+\s*)*", lines[-1]):
        tags = re.findall(r"#([^\s#]+)", lines.pop()) + tags
    topic = re.sub(r"[.&]", "", tags[0])[:50] if tags else ""
    text = "\n".join(lines).strip()
    if sum(map(_size, text)) > TEXT_MAX:
        used, keep = 1, ""
        for ch in text:
            used += _size(ch)
            if used > TEXT_MAX:
                break
            keep += ch
        text = keep.rstrip() + "…"
    return text, topic


def _container(user_id, token, ai=False, **params):
    """is_made_with_ai adds Threads' AI label. If Threads rejects it, post without the label."""
    params = {k: v for k, v in params.items() if v}
    if ai:
        try:
            return _call("POST", f"{user_id}/threads", token, is_made_with_ai="true", **params)["id"]
        except RuntimeError as e:
            if "is_made_with_ai" not in str(e):  # a dropped connection must not lose the label
                raise
            print("加 AI 標籤沒成功，改用不加標籤再試：", e)
    return _call("POST", f"{user_id}/threads", token, **params)["id"]


def _wait(container, token):
    for _ in range(POLLS):
        st = _call("GET", container, token, fields="status,error_message")
        if st.get("status") == "FINISHED":
            return
        if st.get("status") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Threads 處理檔案失敗：{st.get('error_message') or st['status']}")
        time.sleep(POLL_SECONDS)
    raise RuntimeError("Threads 處理檔案超過 5 分鐘")


def publish(token, caption, images=(), video=""):
    me = _call("GET", "me", token, fields="id,username")
    if me.get("username", "").lower() != USERNAME:
        raise RuntimeError(f"權杖是 @{me.get('username')} 的，不是 @{USERNAME}，所以沒有發")
    uid = me["id"]
    text, topic = to_threads_text(caption)
    if video:
        container = _container(uid, token, ai=True, media_type="VIDEO", video_url=video, text=text, topic_tag=topic)
    elif len(images) == 1:
        container = _container(uid, token, media_type="IMAGE", image_url=images[0], text=text, topic_tag=topic)
    else:
        kids = [_container(uid, token, media_type="IMAGE", image_url=u, is_carousel_item="true") for u in images]
        for k in kids:
            _wait(k, token)
        container = _container(uid, token, media_type="CAROUSEL", children=",".join(kids), text=text, topic_tag=topic)
    _wait(container, token)
    try:
        return _call("POST", f"{uid}/threads_publish", token, creation_id=container)["id"]
    except RuntimeError as e:
        raise RuntimeError(f"{e}。這篇可能已經發出去了，要自己補發前請先到 Threads 看") from None


def run(kind):
    token = os.environ.get("THREADS_TOKEN", "").strip()
    if not token:
        print("還沒設定 THREADS_TOKEN，略過 Threads。")
        return
    path = os.path.join(ROOT, "data", FILES[kind])
    with open(path, encoding="utf-8") as f:
        posted = json.load(f)
    entry = posted[-1] if posted else {}
    if not entry.get("ig_media_id") or entry.get("threads"):
        print("沒有要同步到 Threads 的貼文")
        return

    def mark(value):
        entry["threads"] = value
        with open(path, "w", encoding="utf-8") as f:
            json.dump(posted, f, ensure_ascii=False, indent=2)

    mark("unknown")  # stays if the step is cut off halfway
    base = pages_base()
    try:
        media_id = publish(token, entry["caption"], [f"{base}/{p}" for p in entry.get("images", [])],
                           f"{base}/{entry['video']}" if entry.get("video") else "")
        mark(media_id)
        print("已同步到 Threads，編號", media_id)
    except Exception as e:
        mark("failed")
        print(f"::warning::Threads 沒同步成功（IG 已正常發出）：{e}")


def refresh():
    token = os.environ.get("THREADS_TOKEN", "").strip()
    if not token:
        print("還沒設定 THREADS_TOKEN，略過。")
        return
    try:
        r = requests.get("https://graph.threads.com/refresh_access_token", timeout=30,
                         params={"grant_type": "th_refresh_token", "access_token": token})
        new = r.json().get("access_token") if r.status_code < 400 else ""
    except (requests.RequestException, ValueError):
        new = ""
    if not new:
        print("::error::Threads 權杖更新失敗，請重新產生並更新 THREADS_TOKEN")
        sys.exit(1)
    print(f"::add-mask::{new}")
    with open(os.environ["TOKEN_FILE"], "w") as f:
        f.write(new)


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step in FILES:
        run(step)
    elif step == "refresh":
        refresh()
    else:
        print(__doc__)
        sys.exit(2)
