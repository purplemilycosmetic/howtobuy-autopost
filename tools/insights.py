"""Fetch performance numbers for every posted Reel and deal post into data/insights.json.

  python tools/insights.py
Needs IG_TOKEN and IG_USER_ID. Errors per post are recorded, not fatal.
"""
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requests  # noqa: E402
from autopost.instagram import _base  # noqa: E402

TOKEN = os.environ["IG_TOKEN"].strip()
USER = os.environ["IG_USER_ID"].strip()
BASE = _base(TOKEN)


def get(path, **params):
    params["access_token"] = TOKEN
    r = requests.get(f"{BASE}/{path}", params=params, timeout=30)
    return r.json()


def media_stats(mid, metrics):
    out = get(mid, fields="caption,media_type,media_product_type,like_count,comments_count,timestamp,permalink,is_ai_generated")
    out.pop("caption", None)
    ins = get(f"{mid}/insights", metric=metrics)
    if "data" in ins:
        for m in ins["data"]:
            out[m["name"]] = m["values"][0]["value"] if m.get("values") else m.get("total_value", {}).get("value")
    else:
        out["insights_error"] = ins.get("error", {}).get("message", str(ins))[:200]
    return out


def main():
    acct = get(USER, fields="username,followers_count,media_count")
    rows = []
    for fname, kind, metrics in [
        ("data/posted.json", "reel", "views,reach,saved,shares,comments,likes,total_interactions,ig_reels_avg_watch_time"),
        ("data/deals_posted.json", "deal", "views,reach,saved,shares,comments,likes,total_interactions"),
    ]:
        for p in json.load(open(fname)):
            mid = p.get("ig_media_id")
            if not mid:
                continue
            s = media_stats(mid, metrics)
            s.update({"kind": kind, "name": p.get("name") or p.get("title"), "id": mid})
            rows.append(s)
    data = {"fetched_at": datetime.now(timezone.utc).isoformat(), "account": acct, "posts": rows}
    json.dump(data, open("data/insights.json", "w"), ensure_ascii=False, indent=2)
    print(json.dumps(acct, ensure_ascii=False))
    for r in rows:
        print(r.get("kind"), r.get("name"), "views", r.get("views"), "reach", r.get("reach"),
              "likes", r.get("like_count"), "comments", r.get("comments_count"), r.get("insights_error", ""))


if __name__ == "__main__":
    main()
