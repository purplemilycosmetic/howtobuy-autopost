"""Render a deals image post (1080x1350 JPEG) from a JSON spec.

  python tools/render_deal.py spec.json out.jpg

spec = {
  "kicker": "超商咖啡優惠",          # small label on top
  "title": "這週喝咖啡最省的方法",    # big headline
  "subtitle": "12/18 整理｜手刀收藏",
  "rows": [ {"store": "全家", "item": "大杯特濃美式/拿鐵", "offer": "第 2 杯 10 元",
             "when": "12/18–12/22", "note": "門市、APP 都可"} ],
  "footer": "活動以各通路官方公告為準"
}
"""
import base64
import html
import json
import os
import sys

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
COLORS = ["#7c3aed", "#db2777", "#0891b2", "#ea580c", "#16a34a", "#2563eb", "#ca8a04"]


def build_html(spec):
    av = base64.b64encode(open(os.path.join(HERE, "avatar.jpg"), "rb").read()).decode()
    e = html.escape
    rows = []
    for i, r in enumerate(spec["rows"]):
        c = COLORS[i % len(COLORS)]
        note = f'<div class="note">{e(r["note"])}</div>' if r.get("note") else ""
        rows.append(f'''
        <div class="row">
          <div class="store" style="background:{c}">{e(r["store"])}</div>
          <div class="mid"><div class="item">{e(r["item"])}</div>{note}</div>
          <div class="right"><div class="offer" style="color:{c}">{e(r["offer"])}</div>
            <div class="when">{e(r.get("when",""))}</div></div>
        </div>''')
    n = len(rows)
    item_size = 40 if n <= 4 else 34 if n <= 5 else 30
    offer_size = 50 if n <= 4 else 42 if n <= 5 else 36
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>
    *{{margin:0;padding:0;box-sizing:border-box}}
    body{{width:1080px;height:1350px;font-family:"Noto Sans CJK TC","Noto Sans TC",sans-serif;
      background:linear-gradient(160deg,#f5f0ff 0%,#ffe9f3 55%,#fff7e6 100%);color:#1f1530;
      padding:70px 64px 56px;display:flex;flex-direction:column}}
    .top{{display:flex;align-items:center;gap:22px}}
    .av{{width:96px;height:96px;border-radius:50%;border:5px solid #fff;box-shadow:0 6px 18px rgba(124,58,237,.25)}}
    .kicker{{display:inline-block;background:#1f1530;color:#fff;font-weight:700;font-size:34px;padding:8px 22px;border-radius:999px}}
    .handle{{font-size:28px;color:#7c3aed;font-weight:700;margin-top:8px}}
    h1{{font-size:{86 if len(spec["title"])<=11 else 72}px;line-height:1.15;font-weight:900;margin:40px 0 10px;letter-spacing:1px}}
    .sub{{font-size:34px;color:#6b5b85;font-weight:500;margin-bottom:34px}}
    .list{{display:flex;flex-direction:column;gap:20px;flex:1}}
    .row{{background:#fff;border-radius:28px;padding:24px 28px;display:flex;align-items:center;gap:22px;
      box-shadow:0 8px 24px rgba(31,21,48,.08)}}
    .store{{color:#fff;font-weight:800;font-size:30px;padding:12px 16px;border-radius:16px;min-width:130px;text-align:center;line-height:1.2}}
    .mid{{flex:1;min-width:0}}
    .item{{font-size:{item_size}px;font-weight:700;line-height:1.25}}
    .note{{font-size:26px;color:#7a6c90;margin-top:6px}}
    .right{{text-align:right;max-width:330px}}
    .offer{{font-size:{offer_size}px;font-weight:900;line-height:1.1}}
    .when{{font-size:26px;color:#7a6c90;margin-top:8px;font-weight:600}}
    .foot{{margin-top:26px;font-size:26px;color:#8a7ba3;display:flex;justify-content:space-between}}
    </style></head><body>
    <div class="top"><img class="av" src="data:image/jpeg;base64,{av}">
      <div><div class="kicker">{e(spec["kicker"])}</div><div class="handle">@howtobuy_ai 紫然的省錢筆記</div></div></div>
    <h1>{e(spec["title"])}</h1>
    <div class="sub">{e(spec.get("subtitle",""))}</div>
    <div class="list">{"".join(rows)}</div>
    <div class="foot"><span>{e(spec.get("footer","活動以各通路官方公告為準"))}</span><span>收藏起來 ✦</span></div>
    </body></html>'''


def render(spec, out):
    with sync_playwright() as p:
        exe = os.environ.get("CHROMIUM_PATH") or ("/opt/pw-browsers/chromium" if os.path.exists("/opt/pw-browsers/chromium") else None)
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1350})
        pg.set_content(build_html(spec), wait_until="load")
        pg.screenshot(path=out, type="jpeg", quality=92)
        b.close()


if __name__ == "__main__":
    render(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2])
