# 蝦皮選品與跨平台套利監控系統 (MVP)

以蝦皮 (Shopee TW) 熱銷商品為基準，跨平台比對 PChome 24h 與 momo 購物網（預留 1688 / 淘寶 Adapter 介面），扣除成交手續費、金流費、活動加碼、營業稅與包材後，篩選符合真實淨利率的套利進貨標的。

## 1. 安裝環境

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
copy .env.example .env
```

編輯 `.env` 填入 `LLM_API_KEY`（支援 OpenAI 或 Gemini OpenAI-compatible Endpoint），並可依需求調整 `config.yaml`。

## 2. 初始化資料庫與執行測試

```powershell
python main.py init-db
pytest -v
```

## 3. 採集蝦皮商品資料 (雙模式)

### 模式 A：Chrome Extension 人工瀏覽攔截（推薦，防風控）
1. 啟動本地接收端：
   ```powershell
   python main.py receiver
   ```
2. 打開 Chrome `chrome://extensions/` → 開啟「開發人員模式」→「載入未封裝項目」→ 選擇 `chrome_extension/` 資料夾。
3. 直接用 Chrome 瀏覽 `https://shopee.tw` 搜尋頁或商品頁，套件會自動攔截 `search_items` 與 `pdp/get_pc` JSON 並推送到本地 SQLite。

### 模式 B：Playwright 自動抓取器
```powershell
python main.py scrape --keyword "藍牙耳機" --pages 1 --pdp
```

## 4. 執行跨平台比對與啟動 Dashboard

```powershell
# 執行 Step 1~4 跨平台比對與淨利試算
python main.py match

# 啟動 Streamlit 單頁 Dashboard (動態調參 + CSV/Excel 匯出)
streamlit run src/dashboard/app.py
```

## 5. 價格與庫存 Re-check 排程

```powershell
# 單次重檢
python main.py recheck

# 啟動定期排程 (間隔由 config.yaml 的 recheck_interval_hours 控制)
python main.py schedule
```
