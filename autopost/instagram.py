"""Publish Reels and image posts with the Instagram API."""

import os
import time

import requests

API_VERSION = os.environ.get("IG_API_VERSION", "v24.0")


def _base(token):
    # Instagram-login tokens start with "IG"; Facebook/business tokens use graph.facebook.com.
    host = "graph.instagram.com" if token.startswith("IG") else "graph.facebook.com"
    return f"https://{host}/{API_VERSION}"


def _check(r):
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API 錯誤 {r.status_code}: {r.text[:500]}")
    return r.json()


def _create_container(BASE, user_id, data, ai_generated=False):
    """Create a media container. With ai_generated, ask Instagram to add its "AI info"
    label (is_ai_generated, Instagram Platform changelog 2026-06-22). If Instagram rejects
    that parameter, create the container again without it so the post still goes out."""
    if ai_generated:
        r = requests.post(f"{BASE}/{user_id}/media", data={**data, "is_ai_generated": "true"}, timeout=60)
        if r.status_code < 400:
            print("已加上 AI 資訊標籤")
            return r.json()["id"]
        print("AI 標籤參數被拒，改用不加標籤發文:", r.text[:300])
    return _check(requests.post(f"{BASE}/{user_id}/media", data=data, timeout=60))["id"]


def publish_reel(video_url, caption):
    token = os.environ["IG_TOKEN"].strip()
    user_id = os.environ["IG_USER_ID"].strip()
    BASE = _base(token)

    data = {"media_type": "REELS", "video_url": video_url, "caption": caption,
            "share_to_feed": "true", "access_token": token}
    container = _create_container(BASE, user_id, data, ai_generated=True)
    print("IG 影片上傳中，container:", container)

    for _ in range(60):  # up to ~10 minutes
        time.sleep(10)
        status = _check(requests.get(
            f"{BASE}/{container}", params={"fields": "status_code,status", "access_token": token}, timeout=30,
        ))
        code = status.get("status_code")
        print("狀態:", code)
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"IG 處理影片失敗: {status}")
    else:
        raise RuntimeError("IG 處理影片超過 10 分鐘")

    media_id = _check(requests.post(
        f"{BASE}/{user_id}/media_publish",
        data={"creation_id": container, "access_token": token}, timeout=60,
    ))["id"]
    print("發布成功，media id:", media_id)
    return media_id


def _wait_ready(BASE, container, token, minutes=10):
    for _ in range(minutes * 6):
        status = _check(requests.get(
            f"{BASE}/{container}", params={"fields": "status_code,status", "access_token": token}, timeout=30,
        ))
        code = status.get("status_code")
        if code in (None, "FINISHED"):
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"IG 處理失敗: {status}")
        time.sleep(10)
    raise RuntimeError("IG 處理超過時間")


def publish_images(image_urls, caption):
    """One JPEG = single photo post; 2 to 10 JPEGs = carousel."""
    token = os.environ["IG_TOKEN"].strip()
    user_id = os.environ["IG_USER_ID"].strip()
    BASE = _base(token)

    if len(image_urls) == 1:
        container = _check(requests.post(
            f"{BASE}/{user_id}/media",
            data={"image_url": image_urls[0], "caption": caption, "access_token": token}, timeout=60,
        ))["id"]
    else:
        children = []
        for url in image_urls[:10]:
            cid = _check(requests.post(
                f"{BASE}/{user_id}/media",
                data={"image_url": url, "is_carousel_item": "true", "access_token": token}, timeout=60,
            ))["id"]
            _wait_ready(BASE, cid, token, minutes=3)
            children.append(cid)
        container = _check(requests.post(
            f"{BASE}/{user_id}/media",
            data={"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption,
                  "access_token": token}, timeout=60,
        ))["id"]
    _wait_ready(BASE, container, token, minutes=3)
    media_id = _check(requests.post(
        f"{BASE}/{user_id}/media_publish",
        data={"creation_id": container, "access_token": token}, timeout=60,
    ))["id"]
    print("圖文發布成功，media id:", media_id)
    return media_id


def publish_story(media_url, is_video):
    """Share the same video or image to the account's Instagram Story (Emily 2026-12-24).
    Returns the story media id."""
    token = os.environ["IG_TOKEN"].strip()
    user_id = os.environ["IG_USER_ID"].strip()
    BASE = _base(token)
    data = {"media_type": "STORIES", "access_token": token}
    data["video_url" if is_video else "image_url"] = media_url
    container = _create_container(BASE, user_id, data, ai_generated=is_video)
    _wait_ready(BASE, container, token, minutes=10)
    media_id = _check(requests.post(
        f"{BASE}/{user_id}/media_publish",
        data={"creation_id": container, "access_token": token}, timeout=60,
    ))["id"]
    print("限時動態發布成功，media id:", media_id)
    return media_id


def share_story(media_url, is_video):
    """Best effort: a failed Story never fails the post itself."""
    try:
        return publish_story(media_url, is_video)
    except Exception as e:  # noqa: BLE001
        print("::warning::限時動態沒發成功：", str(e)[:300])
        return None


def refresh_token(token):
    r = requests.get(
        "https://graph.instagram.com/refresh_access_token",
        params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=30,
    )
    return _check(r)
