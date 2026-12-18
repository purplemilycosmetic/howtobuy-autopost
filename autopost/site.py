"""Build the link-in-bio page (GitHub Pages, docs/index.html)."""

import html
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "docs", "index.html")

PAGE = """<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>howtobuy_ai 蝦皮好物清單</title>
<style>
  body {{ margin: 0; font-family: -apple-system, "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
         background: #fff7f2; color: #222; }}
  main {{ max-width: 560px; margin: 0 auto; padding: 24px 16px 48px; }}
  h1 {{ font-size: 22px; margin: 8px 0 4px; }}
  p.note {{ font-size: 13px; color: #666; margin: 0 0 20px; }}
  input {{ width: 100%; box-sizing: border-box; padding: 12px 14px; font-size: 16px; border: 1px solid #ddd;
           border-radius: 12px; margin-bottom: 16px; }}
  a.item {{ display: flex; gap: 12px; align-items: center; background: #fff; border-radius: 14px; padding: 10px;
            margin-bottom: 10px; text-decoration: none; color: inherit; box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  a.item img {{ width: 64px; height: 64px; object-fit: cover; border-radius: 10px; flex: none; background: #eee; }}
  .num {{ font-weight: 700; color: #ee4d2d; font-size: 15px; }}
  .name {{ font-size: 15px; line-height: 1.35; }}
</style>
</head>
<body>
<main>
  <h1>howtobuy_ai 蝦皮好物清單</h1>
  <p class="note">影片裡說第幾號，就點第幾號。本頁含蝦皮分潤連結，透過連結購買我會獲得分潤，你的價格不變。</p>
  <input id="q" type="search" placeholder="輸入號碼或商品名稱" aria-label="搜尋">
  <div id="list">
{items}
  </div>
</main>
<script>
  const q = document.getElementById('q');
  q.addEventListener('input', () => {{
    const v = q.value.trim().toLowerCase();
    document.querySelectorAll('a.item').forEach(a => {{
      a.style.display = !v || a.dataset.search.includes(v) ? '' : 'none';
    }});
  }});
</script>
</body>
</html>
"""

ITEM = """    <a class="item" href="{link}" target="_blank" rel="noopener sponsored" data-search="{search}">
      <img src="{img}" alt="" loading="lazy">
      <div><div class="num">第 {n} 號</div><div class="name">{name}</div></div>
    </a>"""


def build_site(posted):
    items = []
    for e in sorted(posted, key=lambda e: e["n"], reverse=True):
        items.append(ITEM.format(
            link=html.escape(e["affiliate_link"], quote=True),
            img=html.escape(e["image_url"], quote=True),
            n=e["n"],
            name=html.escape(e["name"]),
            search=html.escape(f"{e['n']} {e['name']}".lower(), quote=True),
        ))
    os.makedirs(os.path.dirname(INDEX), exist_ok=True)
    with open(INDEX, "w", encoding="utf-8") as f:
        f.write(PAGE.format(items="\n".join(items)))
    # Stop GitHub Pages from running Jekyll on the folder.
    open(os.path.join(ROOT, "docs", ".nojekyll"), "w").close()
