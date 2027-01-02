#!/usr/bin/env python3
"""發布前強制驗證腳本：檢查 UTF-8、noindex、零外部依賴、主線與筆記結構、JS 語法與隱私脫敏。"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REQUIRED_NOTE_FIELDS = ("title", "date", "type", "assets", "tags", "falsification")
REQUIRED_THEME_FIELDS = (
    "themeId",
    "title",
    "stance",
    "riskLight",
    "entryTriggers",
    "exitTriggers",
    "downsideRisks",
    "nextOptions",
)
VALID_TYPES = {"明確交易點子", "待驗證假設", "催化劑事件", "市場結論", "背景框架", "背景知識"}
VALID_LIGHTS = {"green", "yellow", "red"}
SENSITIVE_PATTERNS = [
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


def main() -> None:
    if len(sys.argv) < 2:
        fail("用法：python3 scripts/validate_dashboard.py <index.html 路徑>")
    target = Path(sys.argv[1])
    if not target.exists():
        fail(f"找不到檔案：{target}")

    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        fail(f"檔案非合法 UTF-8：{exc}")

    size_bytes = target.stat().st_size
    if size_bytes < 5000:
        fail(f"檔案過小（{size_bytes} bytes），可能建置不完整")
    if size_bytes > 10 * 1024 * 1024:
        fail(f"檔案超過 10 MB（{size_bytes} bytes），不利手機載入")

    # 1. 檢查 noindex
    if not re.search(r'<meta\s+name=["\']robots["\']\s+content=["\']noindex,\s*nofollow["\']', content, re.I):
        fail("缺少 <meta name=\"robots\" content=\"noindex, nofollow\">")

    # 2. 檢查零外部依賴
    if re.search(r'<script[^>]+src=["\']https?://', content, re.I):
        fail("偵測到外部 <script src=\"http...\"> 依賴")
    if re.search(r'<link[^>]+rel=["\']stylesheet["\'][^>]+href=["\']https?://', content, re.I):
        fail("偵測到外部 stylesheet 依賴")
    if re.search(r'<link[^>]+href=["\']https?://[^>]+rel=["\']stylesheet["\']', content, re.I):
        fail("偵測到外部 stylesheet 依賴")
    if re.search(r"@import\s+url\(\s*['\"]?https?://", content, re.I):
        fail("偵測到 CSS @import 外部依賴")

    # 3. 檢查 dashboard-data JSON
    m = re.search(r'<script\s+id=["\']dashboard-data["\']\s+type=["\']application/json["\']\s*>(.*?)</script>', content, re.S)
    if not m:
        fail("缺少 <script id=\"dashboard-data\" type=\"application/json\">")
    try:
        raw_json = m.group(1).replace("<\\/", "</")
        data = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        fail(f"#dashboard-data JSON 解析失敗：{exc}")

    for key in ("generatedAt", "themes", "notes", "outputs", "whiteboards", "whiteboardTemplate"):
        if key not in data:
            fail(f"#dashboard-data 缺少必要欄位：{key}")

    if not isinstance(data["themes"], list) or len(data["themes"]) == 0:
        fail("themes 必須為非空陣列（至少包含 1 條活躍跨資產主線）")
    for idx, th in enumerate(data["themes"]):
        for field in REQUIRED_THEME_FIELDS:
            if field not in th or th[field] in (None, "", []):
                fail(f"第 {idx+1} 條 theme ({th.get('title', '?')}) 缺少或空欄位：{field}")
        if th["riskLight"] not in VALID_LIGHTS:
            fail(f"第 {idx+1} 條 theme riskLight 不合法：{th['riskLight']}")
        for list_field in ("entryTriggers", "exitTriggers", "downsideRisks", "nextOptions"):
            if not isinstance(th[list_field], list):
                fail(f"第 {idx+1} 條 theme 的 {list_field} 必須為陣列")

    if not isinstance(data["notes"], list) or len(data["notes"]) == 0:
        fail("notes 必須為非空陣列")

    for idx, note in enumerate(data["notes"]):
        for field in REQUIRED_NOTE_FIELDS:
            if field not in note or note[field] in (None, ""):
                fail(f"第 {idx+1} 筆 note ({note.get('title', '?')}) 缺少或空欄位：{field}")
        if note["type"] not in VALID_TYPES:
            fail(f"第 {idx+1} 筆 note type 不合法：{note['type']}")
        if not isinstance(note["assets"], list) or not isinstance(note["tags"], list):
            fail(f"第 {idx+1} 筆 note 的 assets/tags 必須為陣列")

    # 3b. 驗證跨資產投委會（icMeetings，允許為空以向後相容）
    ic_meetings = data.get("icMeetings", [])
    if not isinstance(ic_meetings, list):
        fail("icMeetings 必須為陣列")
    required_ic_fields = (
        "id",
        "date",
        "title",
        "cioStance",
        "overallLight",
        "marketViews",
        "crossAssetMatrix",
        "consensus",
        "redTeamDissents",
        "topWatchIndicators",
        "coreTargets",
        "themeLightRecommendations",
    )
    list_ic_fields = (
        "marketViews",
        "crossAssetMatrix",
        "consensus",
        "redTeamDissents",
        "topWatchIndicators",
        "coreTargets",
        "themeLightRecommendations",
    )
    for idx, ic in enumerate(ic_meetings):
        if not isinstance(ic, dict):
            fail(f"第 {idx+1} 期 icMeeting 必須為物件")
        for field in required_ic_fields:
            if field not in ic or ic[field] in (None, "", []):
                fail(f"第 {idx+1} 期 icMeeting ({ic.get('title', '?')}) 缺少或空欄位：{field}")
        if ic["overallLight"] not in VALID_LIGHTS:
            fail(f"第 {idx+1} 期 icMeeting overallLight 不合法：{ic['overallLight']}")
        for lf in list_ic_fields:
            if not isinstance(ic[lf], list) or len(ic[lf]) == 0:
                fail(f"第 {idx+1} 期 icMeeting 的 {lf} 必須為非空陣列")
        if len(ic["topWatchIndicators"]) < 3:
            fail(f"第 {idx+1} 期 icMeeting 的 topWatchIndicators 至少需 3 項")

    # 4. 抽出所有非 JSON <script> 區塊執行 node --check
    script_blocks = re.findall(r"<script(?![^>]*type=[\"']application/json[\"'])[^>]*>(.*?)</script>", content, re.S | re.I)
    if not script_blocks:
        fail("找不到任何前端互動 <script> 區塊")
    for s_idx, js_code in enumerate(script_blocks, 1):
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(js_code)
            tf_path = Path(tf.name)
        try:
            proc = subprocess.run(["node", "--check", str(tf_path)], capture_output=True, text=True)
            if proc.returncode != 0:
                fail(f"第 {s_idx} 個 script 區塊 JS 語法錯誤：\n{proc.stderr}")
        finally:
            tf_path.unlink(missing_ok=True)

    # 5. 隱私與機敏資訊掃描
    for pat in SENSITIVE_PATTERNS:
        if re.search(pat, content):
            fail(f"偵測到疑似機敏資訊或金鑰格式：{pat}")

    print(
        f"[驗證通過] {target.name}｜大小：{size_bytes/1024:.1f} KB｜"
        f"投委會：{len(ic_meetings)} 期｜活主線：{len(data['themes'])} 條｜"
        f"證據／框架：{len(data['notes'])} 筆｜策略報告：{len(data['outputs'])} 篇｜"
        f"白板：{len(data['whiteboards'])} 份｜JS 語法與零依賴檢查 OK"
    )


if __name__ == "__main__":
    main()
