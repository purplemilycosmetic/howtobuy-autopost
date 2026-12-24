# howtobuy-autopost

每天台灣時間約下午 5 點，自動替 IG 帳號 howtobuy_ai 發一支蝦皮好物 Reel。

## 每天做什麼

1. 從商品清單拿下一個還沒發過的商品
2. 用 Gemini 寫繁中配音稿和 IG 說明文字（含分潤揭露）
3. 做 1080x1920 直式影片：商品照片慢慢放大、AI 配音、字幕、結尾「找第 N 號」
4. 更新商品連結頁（放在 IG 個人簡介的那個網址）
5. 發到 Instagram

## 商品清單

用 Google 試算表，第一列欄位名稱：

| 商品名稱 | 商品網址 | 分潤連結 | 圖片網址 | 賣點 |
| --- | --- | --- | --- | --- |

- 分潤連結：蝦皮分潤後台產生的短連結
- 圖片網址：在蝦皮商品圖上按右鍵「複製圖片網址」。多張圖用空格隔開，最多 4 張
- 賣點：可以空白，寫了文案會比較準

試算表：檔案 → 共用 → 發布到網路 → 選工作表、格式選「逗號分隔值 (.csv)」→ 發布 → 複製網址。
到本程式庫 Settings → Secrets and variables → Actions → Variables → New repository variable，
名稱 `PRODUCTS_CSV_URL`，值貼上網址。

沒設定的話，會改讀本程式庫裡的 `products.csv`。

## 要設定的金鑰（Settings → Secrets and variables → Actions → Secrets）

| 名稱 | 內容 |
| --- | --- |
| `IG_TOKEN` | Instagram 權杖 |
| `IG_USER_ID` | Instagram 帳號編號 |
| `GEMINI_API_KEY` | Google AI Studio 的 API 金鑰 |
| `THREADS_TOKEN`（選填） | Threads 權杖。有設定的話，IG 發出後會同步發到 Threads；沒設定就只發 IG |
| `GH_PAT`（選填） | 讓權杖每月自動更新 |

## 其他

- 商品連結頁：Settings → Pages → Source 選 Deploy from a branch，Branch 選 `main`、資料夾 `/docs`
- 手動發一篇：Actions → 每日發片 → Run workflow
- 失敗時 GitHub 會寄 email 通知
