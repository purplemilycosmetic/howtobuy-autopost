"""Publish a Reel with the Instagram API (Instagram Login, no Facebook Page)."""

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


def publish_reel(video_url, caption):
    token = os.environ["IG_TOKEN"].strip()
    user_id = os.environ["IG_USER_ID"].strip()
    BASE = _base(token)

    container = _check(requests.post(
        f"{BASE}/{user_id}/media",
        data={"media_type": "REELS", "video_url": video_url, "caption": caption,
              "share_to_feed": "true", "access_token": token},
        timeout=60,
    ))["id"]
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


def refresh_token(token):
    r = requests.get(
        "https://graph.instagram.com/refresh_access_token",
        params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=30,
    )
    return _check(r)
