# 投資交易研究檢視台（Invest Research Dashboard）

本儲存庫用於透過 **GitHub Pages** 發布專為 iPhone 直向閱讀優化（Mobile-First Responsive）的單頁投資研究檢視台 `index.html`，搭配純 Python 3.12 標準函式庫建置與驗證工具。

## 目錄結構

- `index.html`：零外部依賴、可離線瀏覽、支援自動深淺模式與 `<meta name="robots" content="noindex, nofollow">` 的響應式檢視台。
- `scripts/md_parser.py`：YAML Frontmatter 解析與具 XSS 安全防護的 Markdown 轉 HTML 模組。
- `scripts/build_dashboard.py`：讀取結構化筆記、白板骨架與正式策略報告，產出 `index.html` 與 `index.md` 索引總表。
- `scripts/build_memo_html.py`：將單篇策略備忘錄（`.md`）轉換為獨立手機版 `.html`。
- `scripts/validate_dashboard.py`：發布前強制檢核（UTF-8、`noindex`、零外部依賴、JSON 結構、JS 語法與隱私關鍵字檢查）。

## 使用方式

```bash
python3 scripts/build_dashboard.py \
  --processed-dir <processed_dir> \
  --whiteboard-dir <whiteboard_dir> \
  --outputs-dir <outputs_dir> \
  --template-whiteboard <template_whiteboard.md> \
  --out-html index.html \
  --out-index-md <index.md>

python3 scripts/validate_dashboard.py index.html
```

## 隱私原則

原始素材與個人敏感資訊僅保存於私密雲端硬碟；本儲存庫與腳本不包含任何金鑰、雲端資料夾 ID 或個人帳戶明細。
