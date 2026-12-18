"""Write the voiceover lines and IG caption with the Gemini API (free tier)."""

import json
import os

import requests

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

PROMPT = """你是台灣 Instagram 好物推薦帳號 howtobuy_ai 的短影音編劇。
請替下面這個蝦皮商品寫一支 15 到 25 秒的直式短影音配音稿和 IG 說明文字。

商品名稱：{name}
商品網址：{product_url}
賣點備註（可能是空的）：{notes}

規則：
- 全部用台灣繁體中文和台灣用語，口語、像朋友推薦，不要像廣告。
- 只能寫商品名稱和賣點備註裡看得出來的事，不要編造規格、價格、折扣、銷量、療效或醫療功效。
- hook 是影片開頭大字，最多 14 個字，要讓人停下來看（例如點出痛點或情境）。
- lines 是配音句子，4 到 6 句，每句最多 22 個字，不要加表情符號。不要寫「連結在個人簡介」，程式會自己加。
- caption 是 IG 說明文字，2 到 4 行，第一行要吸引人，可以用 1 到 2 個表情符號，不要放 hashtag，不要放連結。
- hashtags 給 4 個跟商品有關的中文 hashtag，每個都以 # 開頭。
- 不要用破折號（——）。

只回傳 JSON：{{"hook": "...", "lines": ["...", "..."], "caption": "...", "hashtags": ["#...", "#..."]}}
"""


def _fallback(product):
    name = product["name"]
    return {
        "hook": "最近很多人在問這個",
        "lines": [
            f"今天想跟你分享 {name[:20]}",
            "蝦皮上最近很多人在買",
            "我把重點整理好了，有需要可以參考看看",
        ],
        "caption": f"今天的蝦皮好物：{name}",
        "hashtags": ["#蝦皮好物", "#好物推薦", "#開箱", "#生活好物"],
    }


def write_script(product):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        print("GEMINI_API_KEY 未設定，用預設文案")
        return _fallback(product)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {
        "contents": [{"parts": [{"text": PROMPT.format(**product)}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
    }
    try:
        r = requests.post(url, params={"key": key}, json=body, timeout=90)
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
        lines = [s.strip() for s in data.get("lines", []) if s.strip()]
        if not data.get("hook") or not lines or not data.get("caption"):
            raise ValueError("missing fields")
        data["lines"] = lines[:6]
        data["hashtags"] = [h if h.startswith("#") else "#" + h for h in data.get("hashtags", [])][:5]
        for k in ("hook", "caption"):
            data[k] = data[k].replace("——", "，").replace("—", "，")
        data["lines"] = [s.replace("——", "，").replace("—", "，") for s in data["lines"]]
        return data
    except Exception as e:  # keep the daily post going even if Gemini fails
        print("Gemini 失敗，用預設文案：", e)
        return _fallback(product)


def build_caption(script, n):
    tags = ["#蝦皮分潤", "#蝦皮好物"] + [t for t in script["hashtags"] if t not in ("#蝦皮分潤", "#蝦皮好物")]
    return (
        f"{script['caption']}\n\n"
        f"🛒 商品連結：點個人簡介的連結，找第 {n} 號\n\n"
        "＊本篇含蝦皮分潤連結，透過連結購買我會獲得分潤，你的價格不變。\n\n"
        + " ".join(tags[:6])
    )
