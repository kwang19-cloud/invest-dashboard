#!/usr/bin/env python3
"""將單篇步驟 C 策略報告（Markdown）轉換為獨立手機版零依賴 HTML。"""

from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from md_parser import markdown_to_html, parse_frontmatter  # noqa: E402


MEMO_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="robots" content="noindex, nofollow">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-title" content="策略備忘錄">
  <title>{title_esc}</title>
  <style>
    :root {{
      --bg: #f4f7f9;
      --surface: #ffffff;
      --surface-2: #edf2f6;
      --text: #111827;
      --muted: #526071;
      --border: #d8e1e8;
      --accent: #0f766e;
      --accent-soft: #e6f4f2;
      --danger: #b42318;
      --danger-soft: #fef3f2;
      --warn: #b54708;
      --warn-soft: #fffaeb;
      --shadow: 0 2px 10px rgba(15, 23, 42, 0.06);
      --radius: 14px;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0b1218;
        --surface: #121c25;
        --surface-2: #182531;
        --text: #e8eef4;
        --muted: #9aa9b8;
        --border: #243546;
        --accent: #2dd4bf;
        --accent-soft: rgba(45, 212, 191, 0.14);
        --danger: #fda29b;
        --danger-soft: rgba(240, 68, 56, 0.14);
        --warn: #fec84b;
        --warn-soft: rgba(247, 144, 9, 0.14);
        --shadow: 0 2px 12px rgba(0, 0, 0, 0.35);
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 0 0 calc(32px + env(safe-area-inset-bottom));
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
      font-size: 16px;
      line-height: 1.72;
      -webkit-font-smoothing: antialiased;
    }}
    .wrap {{
      max-width: 760px;
      margin: 0 auto;
      padding: 16px 16px 40px;
    }}
    .hero {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px 18px 16px;
      box-shadow: var(--shadow);
      margin-bottom: 16px;
    }}
    .badge-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }}
    .badge {{
      display: inline-block;
      font-size: 12px;
      font-weight: 600;
      padding: 3px 9px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
    }}
    .badge.sample {{ background: var(--warn-soft); color: var(--warn); }}
    .badge.date {{ background: var(--surface-2); color: var(--muted); }}
    h1 {{ font-size: 22px; line-height: 1.38; margin: 0 0 10px; }}
    .meta-strip {{
      font-size: 13px;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
    }}
    .chain {{
      margin-top: 12px;
      padding: 10px 12px;
      background: var(--accent-soft);
      border-left: 3px solid var(--accent);
      border-radius: 8px;
      font-size: 14px;
      font-weight: 500;
    }}
    .falsify {{
      margin-top: 10px;
      padding: 10px 12px;
      background: var(--danger-soft);
      border-left: 3px solid var(--danger);
      border-radius: 8px;
      font-size: 13.5px;
      color: var(--text);
    }}
    article {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 20px 18px;
      box-shadow: var(--shadow);
    }}
    article h1 {{ font-size: 20px; margin-top: 1.2em; }}
    article h2 {{
      font-size: 18px;
      margin: 1.5em 0 0.6em;
      padding-bottom: 6px;
      border-bottom: 2px solid var(--accent-soft);
      color: var(--text);
    }}
    article h3 {{ font-size: 16px; margin: 1.2em 0 0.45em; color: var(--accent); }}
    article h4 {{ font-size: 15px; margin: 1em 0 0.35em; }}
    article p {{ margin: 0 0 1em; text-align: left; }}
    article ul, article ol {{ padding-left: 20px; margin: 0 0 1em; }}
    article li {{ margin-bottom: 0.45em; }}
    article blockquote {{
      margin: 0 0 1em;
      padding: 10px 14px;
      background: var(--surface-2);
      border-left: 3px solid var(--accent);
      border-radius: 8px;
      color: var(--muted);
    }}
    article blockquote p:last-child {{ margin-bottom: 0; }}
    article code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.88em;
      padding: 2px 5px;
      border-radius: 5px;
      background: var(--surface-2);
    }}
    article pre {{
      overflow-x: auto;
      padding: 12px;
      border-radius: 10px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      font-size: 13px;
      line-height: 1.55;
    }}
    article hr {{
      border: none;
      border-top: 1px solid var(--border);
      margin: 1.4em 0;
    }}
    .table-wrap {{ overflow-x: auto; margin: 0 0 1.1em; border: 1px solid var(--border); border-radius: 10px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; min-width: 420px; }}
    th, td {{ padding: 9px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }}
    th {{ background: var(--surface-2); font-weight: 600; }}
    tr:last-child td {{ border-bottom: none; }}
    a {{ color: var(--accent); text-decoration: none; font-weight: 500; }}
    a:hover {{ text-decoration: underline; }}
    .footer {{
      margin-top: 18px;
      font-size: 12.5px;
      color: var(--muted);
      text-align: center;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <div class="badge-row">
        <span class="badge">策略備忘錄</span>
        <span class="badge date">{date_esc}</span>
        <span class="badge date">{version_esc}</span>
        {sample_badge}
      </div>
      <h1>{title_esc}</h1>
      <div class="meta-strip">
        <span>資產：{assets_esc}</span>
        <span>標的：{tickers_esc}</span>
      </div>
      {chain_block}
      {falsify_block}
    </header>
    <article>
      {body_html}
    </article>
    <footer class="footer">
      本頁已設為 noindex，僅供個人研究檢視參考，不構成任何投資邀約或建議。
    </footer>
  </div>
</body>
</html>
"""


def render_memo_html(input_md: Path) -> str:
    text = input_md.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(text)
    title = str(meta.get("title") or input_md.stem)
    date = str(meta.get("date") or "")
    version = str(meta.get("version") or "v1")
    assets = meta.get("assets") or []
    tickers = meta.get("tickers") or []
    chain = str(meta.get("transmission") or "")
    falsify = str(meta.get("falsification") or "")
    is_sample = bool(meta.get("is_sample", False))

    chain_block = f'<div class="chain"><strong>跨資產傳導鏈：</strong>{html.escape(chain)}</div>' if chain else ""
    falsify_block = f'<div class="falsify"><strong>推翻／失效警示：</strong>{html.escape(falsify)}</div>' if falsify else ""
    sample_badge = '<span class="badge sample">[範例]</span>' if is_sample else ""

    return MEMO_HTML_TEMPLATE.format(
        title_esc=html.escape(title),
        date_esc=html.escape(date),
        version_esc=html.escape(version),
        sample_badge=sample_badge,
        assets_esc=html.escape("、".join(str(a) for a in assets) or "跨資產"),
        tickers_esc=html.escape(", ".join(str(t) for t in tickers) or "—"),
        chain_block=chain_block,
        falsify_block=falsify_block,
        body_html=markdown_to_html(body),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="轉換單篇策略報告 Markdown 為獨立手機版 HTML")
    parser.add_argument("--input-md", required=True, help="輸入 .md 檔案路徑")
    parser.add_argument("--out-html", required=True, help="輸出 .html 檔案路徑")
    args = parser.parse_args()

    in_path = Path(args.input_md)
    out_path = Path(args.out_html)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_text = render_memo_html(in_path)
    out_path.write_text(html_text, encoding="utf-8")
    print(f"已產生策略報告 HTML：{out_path} ({out_path.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    main()
