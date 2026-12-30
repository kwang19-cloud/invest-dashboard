#!/usr/bin/env python3
"""YT-Summary 子站發布前強制驗證：檢查 UTF-8、noindex、零外部依賴、JS 語法、日期連結完整性與隱私脫敏。"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DATE_HTML_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.html$")
SENSITIVE_PATTERNS = [
    r"drive\.google\.com",
    r"docs\.google\.com",
    r"Bearer\s+[A-Za-z0-9._\-]{20,}",
    r"ya29\.[A-Za-z0-9._\-]{20,}",
    r"ghp_[A-Za-z0-9]{20,}",
    r"AIza[0-9A-Za-z_\-]{30,}",
    r"券商帳號\s*[:：]\s*\d{5,}",
    r"銀行帳號\s*[:：]\s*\d{6,}",
]


def fail(msg: str) -> None:
    print(f"[驗證失敗] {msg}", file=sys.stderr)
    sys.exit(1)


def check_html_common(path: Path) -> str:
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        fail(f"{path.name} 非合法 UTF-8：{exc}")

    size_bytes = path.stat().st_size
    if size_bytes < 3000:
        fail(f"{path.name} 檔案過小（{size_bytes} bytes），可能建置不完整")

    if not re.search(r'<meta\s+name=["\']robots["\']\s+content=["\']noindex,\s*nofollow["\']', content, re.I):
        fail(f"{path.name} 缺少 <meta name=\"robots\" content=\"noindex, nofollow\">")

    if re.search(r'<script[^>]+src=["\']https?://', content, re.I):
        fail(f"{path.name} 偵測到外部 <script src=\"http...\"> 依賴")
    if re.search(r'<link[^>]+rel=["\']stylesheet["\'][^>]+href=["\']https?://', content, re.I):
        fail(f"{path.name} 偵測到外部 stylesheet 依賴")
    if re.search(r'<link[^>]+href=["\']https?://[^>]+rel=["\']stylesheet["\']', content, re.I):
        fail(f"{path.name} 偵測到外部 stylesheet 依賴")
    if re.search(r"@import\s+url\(\s*['\"]?https?://", content, re.I):
        fail(f"{path.name} 偵測到 CSS @import 外部依賴")

    for pat in SENSITIVE_PATTERNS:
        if re.search(pat, content):
            fail(f"{path.name} 偵測到疑似機敏資訊或 Drive 連結：{pat}")

    script_blocks = re.findall(r"<script(?![^>]*type=[\"']application/json[\"'])[^>]*>(.*?)</script>", content, re.S | re.I)
    for s_idx, js_code in enumerate(script_blocks, 1):
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(js_code)
            tf_path = Path(tf.name)
        try:
            proc = subprocess.run(["node", "--check", str(tf_path)], capture_output=True, text=True)
            if proc.returncode != 0:
                fail(f"{path.name} 第 {s_idx} 個 script 區塊 JS 語法錯誤：\n{proc.stderr}")
        finally:
            tf_path.unlink(missing_ok=True)

    return content


def main() -> None:
    if len(sys.argv) < 2:
        fail("用法：python3 scripts/validate_yt_summary.py <yt-summary 目錄>")
    target_dir = Path(sys.argv[1])
    if not target_dir.is_dir():
        fail(f"找不到目錄：{target_dir}")

    index_path = target_dir / "index.html"
    if not index_path.exists():
        fail(f"缺少主頁：{index_path}")

    index_content = check_html_common(index_path)

    m = re.search(r'<script\s+id=["\']yt-index-data["\']\s+type=["\']application/json["\']\s*>(.*?)</script>', index_content, re.S)
    if not m:
        fail("index.html 缺少 <script id=\"yt-index-data\" type=\"application/json\">")
    try:
        data = json.loads(m.group(1).replace("<\\/", "</"))
    except json.JSONDecodeError as exc:
        fail(f"#yt-index-data JSON 解析失敗：{exc}")

    days = data.get("days")
    if not isinstance(days, list) or len(days) == 0:
        fail("#yt-index-data 的 days 必須為非空陣列")

    expected_dates: set[str] = set()
    total_eps = 0
    for idx, d in enumerate(days):
        ds = str(d.get("date") or "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", ds):
            fail(f"第 {idx+1} 筆 day 日期格式錯誤：{ds}")
        if ds in expected_dates:
            fail(f"重複的日期項目：{ds}")
        expected_dates.add(ds)
        eps = d.get("episodes")
        if not isinstance(eps, list) or len(eps) == 0:
            fail(f"{ds} 缺少 episodes 陣列")
        total_eps += len(eps)

    actual_html_files = {p.name: p for p in sorted(target_dir.glob("*.html")) if p.name != "index.html"}
    expected_names = {f"{d}.html" for d in expected_dates}
    missing = sorted(expected_names - set(actual_html_files.keys()))
    if missing:
        fail(f"缺少對應的單日 HTML：{', '.join(missing)}")
    orphans = sorted(set(actual_html_files.keys()) - expected_names)
    if orphans:
        fail(f"偵測到未登錄於 index 的孤兒 HTML：{', '.join(orphans)}")

    total_kb = index_path.stat().st_size / 1024.0
    for name, path in actual_html_files.items():
        if not DATE_HTML_RE.match(name):
            fail(f"不預期的 HTML 檔名：{name}")
        check_html_common(path)
        total_kb += path.stat().st_size / 1024.0

    print(
        f"[驗證通過] yt-summary｜主頁 + {len(actual_html_files)} 份單日頁｜"
        f"總集數：{total_eps} 集｜總大小：{total_kb:.1f} KB｜noindex、零依賴、JS 與隱私掃描 OK"
    )


if __name__ == "__main__":
    main()
