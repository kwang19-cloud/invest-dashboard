#!/usr/bin/env python3
"""建置「投資交易研究檢視台」單檔離線響應式 HTML 與 index.md 索引總表。"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from md_parser import markdown_to_html, parse_frontmatter, safe_json_for_script  # noqa: E402

DEFAULT_WHITEBOARD_TEMPLATE = """[白板] 主題名稱

A. 預期差：市場目前共識怎麼看？我覺得哪裡可能低估或高估了？
B. 傳導與證據：這個變化會怎麼跨資產傳導（利率／匯率／估值／獲利），我想查哪些數據或供應鏈證據？
C. 擔心風險：什麼情況出現代表我看錯了？有哪些空方反證或時間遞延風險？
D. 初步觀察方向：預計追蹤哪些標的、指標或關鍵催化時點（財報／法說／政策會議）？"""

TYPE_ORDER = {
    "明確交易點子": 0,
    "待驗證假設": 1,
    "催化劑事件": 2,
    "市場結論": 3,
    "背景知識": 4,
    "背景框架": 5,
}


def _to_str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if isinstance(val, str) and val.strip():
        return [p.strip() for p in re.split(r"[,、，]", val) if p.strip()]
    return []


def _extract_summary(body: str, fallback: str = "") -> str:
    if fallback:
        return fallback
    cleaned = re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL)
    for line in cleaned.split("\n"):
        s = line.strip()
        if not s or s.startswith(("#", "---", "|", ">", "```")):
            continue
        s = re.sub(r"\*\*|__|`|\[([^\]]+)\]\([^)]+\)", lambda m: m.group(1) if m.group(1) else "", s)
        if len(s) >= 20:
            return s[:120] + ("…" if len(s) > 120 else "")
    return "點擊展開閱讀完整內容。"


def _load_notes(processed_dir: Path) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    if not processed_dir.exists():
        return notes
    for path in sorted(processed_dir.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        title = str(meta.get("title") or path.stem)
        date = str(meta.get("date") or "")
        ntype = str(meta.get("type") or "背景知識")
        status = str(meta.get("status") or "追蹤中")
        assets = _to_str_list(meta.get("assets")) or ["跨資產"]
        tags = _to_str_list(meta.get("tags"))
        tickers = _to_str_list(meta.get("tickers"))
        transmission = str(meta.get("transmission") or "")
        falsification = str(meta.get("falsification") or "尚未補充具體推翻條件。")
        summary = _extract_summary(body, str(meta.get("summary") or ""))
        source_file = str(meta.get("source_file") or path.name)
        source_url = str(meta.get("source_url") or "")
        drive_url = str(meta.get("drive_archive_url") or meta.get("drive_url") or "")
        is_sample = bool(meta.get("is_sample", False)) or "[範例]" in title or "範例" in path.name

        notes.append(
            {
                "id": path.stem,
                "filename": path.name,
                "title": title,
                "date": date,
                "type": ntype,
                "status": status,
                "assets": assets,
                "tags": tags,
                "tickers": tickers,
                "transmission": transmission,
                "falsification": falsification,
                "summary": summary,
                "isSample": is_sample,
                "sourceFile": source_file,
                "sourceUrl": source_url,
                "driveUrl": drive_url,
                "bodyHtml": markdown_to_html(body),
                "searchText": " ".join(
                    [title, summary, ntype, " ".join(assets), " ".join(tags), " ".join(tickers), transmission, falsification, re.sub(r"\s+", " ", body[:4000])]
                ).lower(),
            }
        )

    notes.sort(key=lambda x: (TYPE_ORDER.get(x["type"], 9), "" if not x["date"] else f"~{x['date']}"), reverse=False)
    # 同一類型內依日期新到舊排序，整體則保留焦點優先順序
    notes.sort(key=lambda x: (0 if x["type"] != "背景框架" else 1, -(int(x["date"].replace("-", "")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["date"]) else 0), TYPE_ORDER.get(x["type"], 9), x["title"]))
    return notes


def _load_outputs(outputs_dir: Path) -> list[dict[str, Any]]:
    outputs: list[dict[str, Any]] = []
    if not outputs_dir.exists():
        return outputs
    for path in sorted(outputs_dir.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        title = str(meta.get("title") or path.stem)
        date = str(meta.get("date") or "")
        version = str(meta.get("version") or "v1")
        status = str(meta.get("status") or "已完成")
        assets = _to_str_list(meta.get("assets")) or ["跨資產"]
        tags = _to_str_list(meta.get("tags"))
        tickers = _to_str_list(meta.get("tickers"))
        transmission = str(meta.get("transmission") or "")
        falsification = str(meta.get("falsification") or "")
        summary = _extract_summary(body, str(meta.get("summary") or ""))
        drive_url = str(meta.get("drive_url") or meta.get("drive_archive_url") or "")
        source_whiteboard = str(meta.get("source_whiteboard") or "")
        is_sample = bool(meta.get("is_sample", False)) or "[範例]" in title or "範例" in path.name

        has_checklist = "假設驗證清單" in body
        has_bear_test = "空方壓力測試" in body
        has_options = "交易策略選項" in body

        outputs.append(
            {
                "id": path.stem,
                "filename": path.name,
                "title": title,
                "date": date,
                "version": version,
                "status": status,
                "assets": assets,
                "tags": tags,
                "tickers": tickers,
                "transmission": transmission,
                "falsification": falsification,
                "summary": summary,
                "isSample": is_sample,
                "driveUrl": drive_url,
                "sourceWhiteboard": source_whiteboard,
                "hasChecklist": has_checklist,
                "hasBearTest": has_bear_test,
                "hasOptions": has_options,
                "bodyHtml": markdown_to_html(body),
                "searchText": " ".join([title, summary, " ".join(assets), " ".join(tags), " ".join(tickers), transmission, falsification]).lower(),
            }
        )
    outputs.sort(key=lambda x: (-(int(x["date"].replace("-", "")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["date"]) else 0), x["title"]))
    return outputs


def _load_whiteboards(whiteboard_dir: Path) -> list[dict[str, Any]]:
    boards: list[dict[str, Any]] = []
    if not whiteboard_dir.exists():
        return boards
    for path in sorted(whiteboard_dir.glob("*.md")):
        if path.name.lower().startswith("template_"):
            continue
        raw = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        clean_body = re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL).strip()
        title = str(meta.get("title") or path.stem)
        date = str(meta.get("date") or "")
        updated = str(meta.get("updated") or date)
        status = str(meta.get("status") or "pending")
        version = str(meta.get("version") or "v1")
        assets = _to_str_list(meta.get("assets"))
        tags = _to_str_list(meta.get("tags"))
        tickers = _to_str_list(meta.get("tickers"))
        last_output = str(meta.get("last_output") or "")
        drive_url = str(meta.get("drive_url") or "")
        is_sample = bool(meta.get("is_sample", False)) or "[範例]" in title or "sample" in path.name.lower()

        boards.append(
            {
                "id": path.stem,
                "filename": path.name,
                "title": title,
                "date": date,
                "updated": updated,
                "status": status,
                "version": version,
                "assets": assets,
                "tags": tags,
                "tickers": tickers,
                "lastOutput": last_output,
                "lastOutputId": Path(last_output).stem if last_output else "",
                "driveUrl": drive_url,
                "isSample": is_sample,
                "bodyText": clean_body,
                "bodyHtml": markdown_to_html(clean_body),
            }
        )
    boards.sort(key=lambda x: (0 if x["status"] != "completed" else 1, -(int(x["updated"].replace("-", "")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["updated"]) else 0), x["title"]))
    return boards


def _load_whiteboard_template(template_path: Path | None) -> str:
    if template_path and template_path.exists():
        raw = template_path.read_text(encoding="utf-8")
        _, body = parse_frontmatter(raw)
        cleaned = re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL).strip()
        if cleaned:
            return cleaned
    return DEFAULT_WHITEBOARD_TEMPLATE


def _build_index_md(
    generated_at: str,
    notes: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    whiteboards: list[dict[str, Any]],
) -> str:
    focus_notes = [n for n in notes if n["type"] != "背景框架"]
    framework_notes = [n for n in notes if n["type"] == "背景框架"]
    pending_wb = [w for w in whiteboards if w["status"] != "completed"]

    lines = [
        "# 投資交易研究檢視台｜索引總表（index.md）",
        "",
        f"> **最後更新（台灣時間）**：{generated_at}",
        f"> **統計**：筆記總數 **{len(notes)}** 筆（焦點研究 **{len(focus_notes)}**／背景框架 **{len(framework_notes)}**）｜策略報告 **{len(outputs)}** 篇｜白板 **{len(whiteboards)}** 份（待擴寫 **{len(pending_wb)}**）",
        "",
        "---",
        "",
        "## 一、正式策略報告（05_Outputs_結論與策略）",
        "",
    ]
    if outputs:
        lines.append("| 日期 | 版本 | 報告標題 | 受影響資產 | 跨資產傳導鏈 | 檔名 |")
        lines.append("| :--- | :---: | :--- | :--- | :--- | :--- |")
        for o in outputs:
            sample = "[範例] " if o["isSample"] else ""
            lines.append(
                f"| {o['date']} | {o['version']} | {sample}{o['title']} | {'、'.join(o['assets'])} | {o['transmission']} | `{o['filename']}` |"
            )
    else:
        lines.append("（目前尚無正式策略報告）")

    lines.extend(["", "## 二、白板骨架追蹤（04_Whiteboard_白板組織）", ""])
    if whiteboards:
        lines.append("| 更新日 | 狀態 | 版本 | 白板標題 | 對應策略報告 | 檔名 |")
        lines.append("| :--- | :---: | :---: | :--- | :--- | :--- |")
        for w in whiteboards:
            st = "已完成" if w["status"] == "completed" else "待擴寫"
            out_ref = f"`{w['lastOutput']}`" if w["lastOutput"] else "—"
            lines.append(f"| {w['updated']} | {st} | {w['version']} | {w['title']} | {out_ref} | `{w['filename']}` |")
    else:
        lines.append("（目前尚無白板骨架）")

    lines.extend(["", "## 三、焦點研究筆記（點子／假設／事件／市場結論）", ""])
    lines.append("| 日期 | 類型 | 標題 | 資產 | 主題標籤 | 推翻／失效條件 |")
    lines.append("| :--- | :---: | :--- | :--- | :--- | :--- |")
    for n in focus_notes:
        sample = "[範例] " if n["isSample"] else ""
        falsify = n["falsification"].replace("|", "／")
        lines.append(
            f"| {n['date']} | {n['type']} | {sample}{n['title']} | {'、'.join(n['assets'])} | {' '.join(n['tags'])} | {falsify} |"
        )

    lines.extend(["", "## 四、背景分析框架（核心方法論）", ""])
    lines.append("| 日期 | 框架標題 | 資產 | 主題標籤 | 檔名 |")
    lines.append("| :--- | :--- | :--- | :--- | :--- |")
    for n in framework_notes:
        lines.append(f"| {n['date']} | {n['title']} | {'、'.join(n['assets'])} | {' '.join(n['tags'])} | `{n['filename']}` |")

    lines.append("")
    return "\n".join(lines)


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="robots" content="noindex, nofollow">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="default">
  <meta name="apple-mobile-web-app-title" content="投資研究台">
  <meta name="theme-color" content="#0f766e" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#0b1218" media="(prefers-color-scheme: dark)">
  <title>投資交易研究檢視台</title>
  <style>
    :root {
      --bg: #f3f6f9;
      --surface: #ffffff;
      --surface-2: #eaf0f5;
      --surface-3: #e0e8ef;
      --text: #0f172a;
      --text-2: #334155;
      --muted: #5b6b7f;
      --border: #d5e0ea;
      --accent: #0f766e;
      --accent-hover: #0d645d;
      --accent-soft: #e6f5f3;
      --blue: #1d4ed8;
      --blue-soft: #eff6ff;
      --amber: #b45309;
      --amber-soft: #fef3c7;
      --danger: #b42318;
      --danger-soft: #fef2f2;
      --purple: #6d28d9;
      --purple-soft: #f5f3ff;
      --slate: #475569;
      --slate-soft: #f1f5f9;
      --shadow: 0 1px 4px rgba(15, 23, 42, 0.06), 0 6px 20px rgba(15, 23, 42, 0.04);
      --radius: 14px;
      --header-bg: rgba(243, 246, 249, 0.88);
    }
    @media (prefers-color-scheme: dark) {
      :root:not([data-theme="light"]) {
        --bg: #0a1117;
        --surface: #111b24;
        --surface-2: #172430;
        --surface-3: #1f3040;
        --text: #eef3f8;
        --text-2: #cbd5e1;
        --muted: #93a4b6;
        --border: #233344;
        --accent: #2dd4bf;
        --accent-hover: #5eead4;
        --accent-soft: rgba(45, 212, 191, 0.14);
        --blue: #60a5fa;
        --blue-soft: rgba(96, 165, 250, 0.15);
        --amber: #fbbf24;
        --amber-soft: rgba(251, 191, 36, 0.15);
        --danger: #fca5a5;
        --danger-soft: rgba(248, 113, 113, 0.14);
        --purple: #c4b5fd;
        --purple-soft: rgba(167, 139, 250, 0.15);
        --slate: #cbd5e1;
        --slate-soft: rgba(148, 163, 184, 0.14);
        --shadow: 0 2px 12px rgba(0, 0, 0, 0.38);
        --header-bg: rgba(10, 17, 23, 0.88);
      }
    }
    :root[data-theme="dark"] {
      --bg: #0a1117;
      --surface: #111b24;
      --surface-2: #172430;
      --surface-3: #1f3040;
      --text: #eef3f8;
      --text-2: #cbd5e1;
      --muted: #93a4b6;
      --border: #233344;
      --accent: #2dd4bf;
      --accent-hover: #5eead4;
      --accent-soft: rgba(45, 212, 191, 0.14);
      --blue: #60a5fa;
      --blue-soft: rgba(96, 165, 250, 0.15);
      --amber: #fbbf24;
      --amber-soft: rgba(251, 191, 36, 0.15);
      --danger: #fca5a5;
      --danger-soft: rgba(248, 113, 113, 0.14);
      --purple: #c4b5fd;
      --purple-soft: rgba(167, 139, 250, 0.15);
      --slate: #cbd5e1;
      --slate-soft: rgba(148, 163, 184, 0.14);
      --shadow: 0 2px 12px rgba(0, 0, 0, 0.38);
      --header-bg: rgba(10, 17, 23, 0.88);
    }

    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    html, body { margin: 0; padding: 0; background: var(--bg); color: var(--text); }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", sans-serif;
      font-size: 15px;
      line-height: 1.55;
      padding-bottom: calc(36px + env(safe-area-inset-bottom));
      -webkit-font-smoothing: antialiased;
    }

    /* Sticky Topbar */
    .topbar {
      position: sticky;
      top: 0;
      z-index: 30;
      background: var(--header-bg);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border-bottom: 1px solid var(--border);
      padding-top: env(safe-area-inset-top);
    }
    .topbar-inner {
      max-width: 980px;
      margin: 0 auto;
      padding: 12px 14px 10px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .brand-mark {
      width: 34px;
      height: 34px;
      border-radius: 10px;
      background: linear-gradient(135deg, #0f766e, #0284c7);
      display: flex;
      align-items: center;
      justify-content: center;
      color: #fff;
      font-weight: 800;
      font-size: 15px;
      flex-shrink: 0;
      letter-spacing: -0.5px;
    }
    .brand-title { font-size: 16px; font-weight: 700; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .brand-sub { font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .theme-btn {
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      border-radius: 999px;
      padding: 6px 11px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      flex-shrink: 0;
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }

    .container {
      max-width: 980px;
      margin: 0 auto;
      padding: 14px 14px 20px;
    }

    /* KPI Grid */
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 14px;
    }
    @media (max-width: 560px) {
      .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    .kpi {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 10px 12px;
      box-shadow: var(--shadow);
    }
    .kpi-label { font-size: 11.5px; color: var(--muted); font-weight: 500; }
    .kpi-value { font-size: 22px; font-weight: 800; color: var(--text); line-height: 1.25; margin-top: 2px; font-variant-numeric: tabular-nums; }
    .kpi-sub { font-size: 11px; color: var(--accent); margin-top: 1px; }

    /* Segmented Tabs */
    .tabs {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 4px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 4px;
      margin-bottom: 14px;
    }
    .tab-btn {
      border: none;
      background: transparent;
      color: var(--muted);
      font-size: 14px;
      font-weight: 700;
      padding: 9px 6px;
      border-radius: 9px;
      cursor: pointer;
      transition: all 0.16s ease;
      white-space: nowrap;
    }
    .tab-btn.active {
      background: var(--surface);
      color: var(--accent);
      box-shadow: 0 1px 4px rgba(15, 23, 42, 0.1);
    }
    .tab-count {
      font-size: 11.5px;
      font-weight: 600;
      opacity: 0.85;
      margin-left: 2px;
    }

    /* Controls */
    .panel {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 12px;
      margin-bottom: 14px;
      box-shadow: var(--shadow);
    }
    .search-row { display: flex; gap: 8px; align-items: center; }
    .search-input {
      flex: 1;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text);
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 15px;
      outline: none;
      min-width: 0;
    }
    .search-input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
    .clear-btn {
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text-2);
      border-radius: 10px;
      padding: 9px 11px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
    }

    /* Scope Quick Toggle */
    .scope-row {
      display: flex;
      gap: 6px;
      margin-top: 10px;
      overflow-x: auto;
      scrollbar-width: none;
      padding-bottom: 2px;
    }
    .scope-row::-webkit-scrollbar { display: none; }
    .scope-pill {
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text-2);
      border-radius: 999px;
      padding: 6px 12px;
      font-size: 12.5px;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
      flex-shrink: 0;
    }
    .scope-pill.active {
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
    }
    :root[data-theme="dark"] .scope-pill.active { color: #05201e; }
    @media (prefers-color-scheme: dark) {
      :root:not([data-theme="light"]) .scope-pill.active { color: #05201e; }
    }

    /* Filter Chip Groups */
    .filter-group { margin-top: 10px; }
    .filter-label {
      font-size: 11px;
      font-weight: 700;
      color: var(--muted);
      letter-spacing: 0.04em;
      margin-bottom: 5px;
    }
    .chip-strip {
      display: flex;
      gap: 6px;
      overflow-x: auto;
      scrollbar-width: none;
      padding-bottom: 2px;
    }
    .chip-strip::-webkit-scrollbar { display: none; }
    .chip {
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text-2);
      border-radius: 999px;
      padding: 5px 10px;
      font-size: 12.5px;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
      flex-shrink: 0;
      transition: all 0.14s ease;
    }
    .chip.selected {
      border-color: var(--accent);
      background: var(--accent-soft);
      color: var(--accent);
      font-weight: 700;
    }
    .filter-toggle-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-top: 10px;
      font-size: 12.5px;
      color: var(--muted);
    }
    .link-btn {
      border: none;
      background: none;
      color: var(--accent);
      font-size: 12.5px;
      font-weight: 700;
      cursor: pointer;
      padding: 2px 4px;
    }

    /* Card List */
    .card-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    @media (max-width: 720px) {
      .card-grid { grid-template-columns: 1fr; }
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 15px;
      box-shadow: var(--shadow);
      cursor: pointer;
      display: flex;
      flex-direction: column;
      gap: 9px;
      transition: transform 0.12s ease, border-color 0.15s ease;
      text-align: left;
    }
    .card:active { transform: scale(0.99); }
    .card:hover { border-color: var(--accent); }
    .card-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .badges { display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }
    .badge {
      display: inline-block;
      font-size: 11.5px;
      font-weight: 700;
      padding: 2.5px 8px;
      border-radius: 999px;
      line-height: 1.4;
    }
    .b-idea { background: var(--accent-soft); color: var(--accent); }
    .b-hypo { background: var(--blue-soft); color: var(--blue); }
    .b-event { background: var(--amber-soft); color: var(--amber); }
    .b-concl { background: var(--purple-soft); color: var(--purple); }
    .b-fw { background: var(--slate-soft); color: var(--slate); }
    .b-sample { background: var(--amber-soft); color: var(--amber); border: 1px dashed var(--amber); }
    .b-done { background: var(--accent-soft); color: var(--accent); }
    .b-pending { background: var(--amber-soft); color: var(--amber); }
    .date-text { font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
    .card-title { font-size: 16px; font-weight: 750; line-height: 1.38; margin: 0; color: var(--text); }
    .card-summary { font-size: 13.5px; color: var(--text-2); line-height: 1.56; margin: 0; }
    .chain-bar {
      background: var(--accent-soft);
      border-left: 3px solid var(--accent);
      border-radius: 7px;
      padding: 7px 10px;
      font-size: 12.5px;
      color: var(--text);
      line-height: 1.45;
    }
    .chain-bar strong { color: var(--accent); }
    .falsify-bar {
      background: var(--danger-soft);
      border-left: 3px solid var(--danger);
      border-radius: 7px;
      padding: 7px 10px;
      font-size: 12.5px;
      color: var(--text);
      line-height: 1.45;
    }
    .falsify-bar strong { color: var(--danger); }
    .meta-tags { display: flex; flex-wrap: wrap; gap: 5px; margin-top: auto; padding-top: 2px; }
    .m-chip {
      font-size: 11.5px;
      padding: 2px 7px;
      border-radius: 6px;
      background: var(--surface-2);
      color: var(--text-2);
      font-weight: 500;
    }
    .m-chip.ticker {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-weight: 700;
      background: var(--surface-3);
      color: var(--text);
    }
    .m-chip.asset { background: var(--blue-soft); color: var(--blue); font-weight: 600; }
    .card-foot {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 12px;
      color: var(--muted);
      padding-top: 6px;
      border-top: 1px dashed var(--border);
    }
    .card-cta { color: var(--accent); font-weight: 700; }

    /* Whiteboard Banner */
    .wb-banner {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 15px;
      margin-bottom: 14px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .wb-banner-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
    .primary-btn {
      border: none;
      background: var(--accent);
      color: #ffffff;
      border-radius: 10px;
      padding: 10px 14px;
      font-size: 14px;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    :root[data-theme="dark"] .primary-btn { color: #05201e; }
    @media (prefers-color-scheme: dark) {
      :root:not([data-theme="light"]) .primary-btn { color: #05201e; }
    }
    .wb-pre {
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 11px 12px;
      font-size: 13px;
      line-height: 1.6;
      white-space: pre-wrap;
      margin: 0;
      color: var(--text-2);
    }

    /* Empty State */
    .empty {
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: var(--radius);
      padding: 36px 20px;
      text-align: center;
      color: var(--muted);
    }

    /* Modal / Drawer */
    .modal-backdrop {
      position: fixed;
      inset: 0;
      z-index: 60;
      background: rgba(9, 15, 22, 0.58);
      backdrop-filter: blur(4px);
      -webkit-backdrop-filter: blur(4px);
      display: none;
      align-items: flex-end;
      justify-content: center;
    }
    .modal-backdrop.open { display: flex; }
    @media (min-width: 720px) {
      .modal-backdrop.open { align-items: center; padding: 24px; }
    }
    .drawer {
      background: var(--surface);
      color: var(--text);
      width: 100%;
      max-width: 820px;
      max-height: 92vh;
      max-height: 92dvh;
      border-radius: 18px 18px 0 0;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      box-shadow: 0 -8px 40px rgba(0, 0, 0, 0.25);
    }
    @media (min-width: 720px) {
      .drawer { border-radius: 18px; max-height: 88vh; }
    }
    .drawer-head {
      padding: 14px 16px 12px;
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      flex-shrink: 0;
      background: var(--surface);
    }
    .drawer-title { font-size: 17.5px; font-weight: 800; line-height: 1.35; margin: 6px 0 0; }
    .close-btn {
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
      width: 34px;
      height: 34px;
      border-radius: 999px;
      font-size: 18px;
      line-height: 1;
      cursor: pointer;
      flex-shrink: 0;
    }
    .drawer-body {
      padding: 16px 16px calc(28px + env(safe-area-inset-bottom));
      overflow-y: auto;
      -webkit-overflow-scrolling: touch;
      font-size: 15.5px;
      line-height: 1.72;
    }
    .drawer-actions { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 14px; }
    .action-link {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 7px 12px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--accent);
      text-decoration: none;
      font-size: 13px;
      font-weight: 700;
    }
    .drawer-body h1 { font-size: 20px; margin: 1.1em 0 0.5em; }
    .drawer-body h2 {
      font-size: 17.5px;
      margin: 1.4em 0 0.55em;
      padding-bottom: 5px;
      border-bottom: 2px solid var(--accent-soft);
    }
    .drawer-body h3 { font-size: 15.5px; margin: 1.1em 0 0.4em; color: var(--accent); }
    .drawer-body h4 { font-size: 14.5px; margin: 0.9em 0 0.35em; }
    .drawer-body p { margin: 0 0 0.9em; }
    .drawer-body ul, .drawer-body ol { padding-left: 20px; margin: 0 0 0.9em; }
    .drawer-body li { margin-bottom: 0.4em; }
    .drawer-body li.task-item { list-style: none; margin-left: -16px; }
    .drawer-body .task-mark { color: var(--accent); font-weight: 700; }
    .drawer-body blockquote {
      margin: 0 0 1em;
      padding: 10px 13px;
      background: var(--surface-2);
      border-left: 3px solid var(--accent);
      border-radius: 8px;
      color: var(--text-2);
    }
    .drawer-body blockquote p:last-child { margin-bottom: 0; }
    .drawer-body code {
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.87em;
      padding: 1.5px 5px;
      border-radius: 5px;
      background: var(--surface-2);
    }
    .drawer-body pre {
      overflow-x: auto;
      padding: 11px;
      border-radius: 10px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      font-size: 12.5px;
      line-height: 1.5;
    }
    .drawer-body hr { border: none; border-top: 1px solid var(--border); margin: 1.3em 0; }
    .drawer-body a { color: var(--accent); text-decoration: none; font-weight: 600; }
    .table-wrap { overflow-x: auto; margin: 0 0 1em; border: 1px solid var(--border); border-radius: 10px; }
    table { width: 100%; border-collapse: collapse; font-size: 13.5px; min-width: 400px; }
    th, td { padding: 8px 9px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { background: var(--surface-2); font-weight: 700; }
    tr:last-child td { border-bottom: none; }

    /* Highlighted memo special callout blocks */
    .memo-section-card {
      border-radius: 12px;
      padding: 12px 14px;
      margin: 12px 0;
      border: 1px solid var(--border);
      background: var(--surface-2);
    }
    .memo-section-card.bear { background: var(--danger-soft); border-color: var(--danger); }
    .memo-section-card.strat { background: var(--accent-soft); border-color: var(--accent); }

    /* Toast */
    .toast {
      position: fixed;
      left: 50%;
      bottom: calc(22px + env(safe-area-inset-bottom));
      transform: translateX(-50%) translateY(16px);
      background: #0f172a;
      color: #ffffff;
      padding: 10px 16px;
      border-radius: 999px;
      font-size: 13.5px;
      font-weight: 600;
      opacity: 0;
      pointer-events: none;
      transition: all 0.2s ease;
      z-index: 90;
      white-space: nowrap;
      box-shadow: 0 6px 20px rgba(0,0,0,0.3);
    }
    .toast.show { opacity: 1; transform: translateX(-50%) translateY(0); }

    footer {
      max-width: 980px;
      margin: 18px auto 0;
      padding: 0 14px;
      text-align: center;
      font-size: 12px;
      color: var(--muted);
    }
    .hidden { display: none !important; }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <div class="brand-mark">IR</div>
        <div style="min-width:0">
          <div class="brand-title">投資交易研究檢視台</div>
          <div class="brand-sub" id="updated-text">資料更新中…</div>
        </div>
      </div>
      <button type="button" class="theme-btn" id="theme-toggle" aria-label="切換深淺模式">🌓 自動</button>
    </div>
  </header>

  <main class="container">
    <section class="kpi-grid" aria-label="研究總覽">
      <div class="kpi">
        <div class="kpi-label">研究筆記總數</div>
        <div class="kpi-value" id="kpi-total">0</div>
        <div class="kpi-sub" id="kpi-fw-sub">含 0 份框架</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">焦點研究／結論</div>
        <div class="kpi-value" id="kpi-focus">0</div>
        <div class="kpi-sub">點子·假設·事件·結論</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">策略報告</div>
        <div class="kpi-value" id="kpi-outputs">0</div>
        <div class="kpi-sub">含空方壓力測試</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">白板追蹤</div>
        <div class="kpi-value" id="kpi-wb">0</div>
        <div class="kpi-sub" id="kpi-wb-sub">0 份待擴寫</div>
      </div>
    </section>

    <nav class="tabs" role="tablist" aria-label="功能分頁">
      <button type="button" class="tab-btn active" data-tab="notes" role="tab" aria-selected="true">研究筆記<span class="tab-count" id="tab-cnt-notes"></span></button>
      <button type="button" class="tab-btn" data-tab="outputs" role="tab" aria-selected="false">策略報告<span class="tab-count" id="tab-cnt-outputs"></span></button>
      <button type="button" class="tab-btn" data-tab="whiteboards" role="tab" aria-selected="false">白板追蹤<span class="tab-count" id="tab-cnt-wb"></span></button>
    </nav>

    <!-- Tab 1: 研究筆記 -->
    <section id="pane-notes" role="tabpanel">
      <div class="panel">
        <div class="search-row">
          <input type="search" id="search-input" class="search-input" placeholder="搜尋標題、Ticker、傳導鏈、標籤或內文…">
          <button type="button" id="reset-filters" class="clear-btn">清除</button>
        </div>

        <div class="scope-row" id="scope-row">
          <button type="button" class="scope-pill active" data-scope="focus">焦點研究（不含框架）</button>
          <button type="button" class="scope-pill" data-scope="all">全部（含框架）</button>
          <button type="button" class="scope-pill" data-scope="framework">僅背景框架</button>
        </div>

        <div id="advanced-filters">
          <div class="filter-group">
            <div class="filter-label">筆記類型</div>
            <div class="chip-strip" id="type-chips"></div>
          </div>
          <div class="filter-group">
            <div class="filter-label">受影響資產（跨資產篩選）</div>
            <div class="chip-strip" id="asset-chips"></div>
          </div>
          <div class="filter-group">
            <div class="filter-label">驅動主題標籤</div>
            <div class="chip-strip" id="tag-chips"></div>
          </div>
        </div>

        <div class="filter-toggle-row">
          <span id="result-count">顯示 0 筆</span>
          <button type="button" class="link-btn" id="toggle-filters-btn">收合篩選條件</button>
        </div>
      </div>

      <div class="card-grid" id="notes-list"></div>
      <div class="empty hidden" id="notes-empty">沒有符合篩選條件的研究筆記，請試著清除部分條件或改為「全部（含框架）」。</div>
    </section>

    <!-- Tab 2: 策略報告 -->
    <section id="pane-outputs" role="tabpanel" class="hidden">
      <div class="card-grid" id="outputs-list"></div>
      <div class="empty hidden" id="outputs-empty">目前尚未產生正式策略報告。</div>
    </section>

    <!-- Tab 3: 白板追蹤 -->
    <section id="pane-whiteboards" role="tabpanel" class="hidden">
      <div class="wb-banner">
        <div class="wb-banner-head">
          <div>
            <div style="font-size:15.5px;font-weight:800;">手機快速新增 `[白板]` 骨架</div>
            <div style="font-size:12.5px;color:var(--muted);">複製以下範本貼到文字或 Google Docs 丟進 `00_Inbox_輸入區`，排程會自動歸入白板區。</div>
          </div>
          <button type="button" class="primary-btn" id="copy-wb-btn">📋 複製 [白板] 範本</button>
        </div>
        <pre class="wb-pre" id="wb-template-pre"></pre>
      </div>
      <div class="card-grid" id="wb-list"></div>
      <div class="empty hidden" id="wb-empty">目前尚無白板骨架。</div>
    </section>
  </main>

  <!-- Reading Drawer -->
  <div class="modal-backdrop" id="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
    <div class="drawer" id="drawer">
      <div class="drawer-head">
        <div style="min-width:0;flex:1">
          <div class="badges" id="drawer-badges"></div>
          <h2 class="drawer-title" id="drawer-title"></h2>
        </div>
        <button type="button" class="close-btn" id="drawer-close" aria-label="關閉">×</button>
      </div>
      <div class="drawer-body" id="drawer-body"></div>
    </div>
  </div>

  <div class="toast" id="toast">已複製</div>

  <footer>
    本檢視台已啟用 noindex 且零外部依賴，原始檔案保存於私密 Google Drive。<br>
    內容僅供個人研究歸納使用，不含個人部位與金額資訊，亦不構成投資建議。
  </footer>

  <script id="dashboard-data" type="application/json">__DASHBOARD_JSON__</script>
  <script>
    (function () {
      "use strict";
      var rawText = document.getElementById("dashboard-data").textContent;
      var DATA = JSON.parse(rawText);

      var state = {
        tab: "notes",
        scope: "focus",
        query: "",
        types: new Set(),
        assets: new Set(),
        tags: new Set(),
        filtersOpen: true,
        theme: localStorage.getItem("invest-theme") || "auto"
      };

      function esc(str) {
        return String(str == null ? "" : str)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;");
      }

      function typeBadgeClass(t) {
        if (t === "明確交易點子") return "b-idea";
        if (t === "待驗證假設") return "b-hypo";
        if (t === "催化劑事件") return "b-event";
        if (t === "市場結論") return "b-concl";
        return "b-fw";
      }

      function toast(msg) {
        var el = document.getElementById("toast");
        el.textContent = msg;
        el.classList.add("show");
        clearTimeout(toast._timer);
        toast._timer = setTimeout(function () { el.classList.remove("show"); }, 2100);
      }

      function applyTheme() {
        var root = document.documentElement;
        var btn = document.getElementById("theme-toggle");
        if (state.theme === "dark") {
          root.setAttribute("data-theme", "dark");
          btn.textContent = "🌙 深色";
        } else if (state.theme === "light") {
          root.setAttribute("data-theme", "light");
          btn.textContent = "☀️ 淺色";
        } else {
          root.removeAttribute("data-theme");
          btn.textContent = "🌓 自動";
        }
      }

      document.getElementById("theme-toggle").addEventListener("click", function () {
        var order = ["auto", "dark", "light"];
        state.theme = order[(order.indexOf(state.theme) + 1) % order.length];
        localStorage.setItem("invest-theme", state.theme);
        applyTheme();
      });

      function initMeta() {
        var focusCount = DATA.notes.filter(function (n) { return n.type !== "背景框架"; }).length;
        var fwCount = DATA.notes.length - focusCount;
        var pendingWb = DATA.whiteboards.filter(function (w) { return w.status !== "completed"; }).length;

        document.getElementById("updated-text").textContent = "更新於 " + DATA.generatedAt;
        document.getElementById("kpi-total").textContent = DATA.notes.length;
        document.getElementById("kpi-fw-sub").textContent = "含 " + fwCount + " 份背景框架";
        document.getElementById("kpi-focus").textContent = focusCount;
        document.getElementById("kpi-outputs").textContent = DATA.outputs.length;
        document.getElementById("kpi-wb").textContent = DATA.whiteboards.length;
        document.getElementById("kpi-wb-sub").textContent = pendingWb + " 份待擴寫";
        document.getElementById("tab-cnt-notes").textContent = " (" + DATA.notes.length + ")";
        document.getElementById("tab-cnt-outputs").textContent = " (" + DATA.outputs.length + ")";
        document.getElementById("tab-cnt-wb").textContent = " (" + DATA.whiteboards.length + ")";
        document.getElementById("wb-template-pre").textContent = DATA.whiteboardTemplate;

        var scopes = document.querySelectorAll(".scope-pill");
        scopes.forEach(function (btn) {
          var s = btn.getAttribute("data-scope");
          if (s === "focus") btn.textContent = "焦點研究（" + focusCount + "）";
          if (s === "all") btn.textContent = "全部（" + DATA.notes.length + "）";
          if (s === "framework") btn.textContent = "僅背景框架（" + fwCount + "）";
        });
      }

      function collectFacetCounts() {
        var typeSet = {}, assetSet = {}, tagSet = {};
        DATA.notes.forEach(function (n) {
          typeSet[n.type] = (typeSet[n.type] || 0) + 1;
          n.assets.forEach(function (a) { assetSet[a] = (assetSet[a] || 0) + 1; });
          n.tags.forEach(function (tg) { tagSet[tg] = (tagSet[tg] || 0) + 1; });
        });
        return {
          types: Object.keys(typeSet).sort(function (a, b) { return typeSet[b] - typeSet[a]; }),
          assets: Object.keys(assetSet).sort(function (a, b) { return assetSet[b] - assetSet[a]; }),
          tags: Object.keys(tagSet).sort(function (a, b) { return tagSet[b] - tagSet[a]; }),
          typeCounts: typeSet,
          assetCounts: assetSet,
          tagCounts: tagSet
        };
      }

      function renderFilterChips() {
        var facets = collectFacetCounts();
        function fill(containerId, items, counts, selectedSet, key) {
          var el = document.getElementById(containerId);
          el.innerHTML = items.map(function (item) {
            var active = selectedSet.has(item) ? " selected" : "";
            return '<button type="button" class="chip' + active + '" data-kind="' + key + '" data-val="' + esc(item) + '">' + esc(item) + ' <span style="opacity:.65">' + counts[item] + '</span></button>';
          }).join("");
        }
        fill("type-chips", facets.types, facets.typeCounts, state.types, "types");
        fill("asset-chips", facets.assets, facets.assetCounts, state.assets, "assets");
        fill("tag-chips", facets.tags, facets.tagCounts, state.tags, "tags");

        document.querySelectorAll("#advanced-filters .chip").forEach(function (btn) {
          btn.addEventListener("click", function () {
            var kind = btn.getAttribute("data-kind");
            var val = btn.getAttribute("data-val");
            var setObj = state[kind];
            if (setObj.has(val)) setObj.delete(val);
            else setObj.add(val);
            renderFilterChips();
            renderNotes();
          });
        });
      }

      function matchNotes() {
        var q = state.query.trim().toLowerCase();
        return DATA.notes.filter(function (n) {
          if (state.scope === "focus" && n.type === "背景框架") return false;
          if (state.scope === "framework" && n.type !== "背景框架") return false;
          if (state.types.size > 0 && !state.types.has(n.type)) return false;
          if (state.assets.size > 0) {
            var hitA = n.assets.some(function (a) { return state.assets.has(a); });
            if (!hitA) return false;
          }
          if (state.tags.size > 0) {
            var hitT = n.tags.some(function (t) { return state.tags.has(t); });
            if (!hitT) return false;
          }
          if (q && n.searchText.indexOf(q) === -1) return false;
          return true;
        });
      }

      function renderNotes() {
        var list = matchNotes();
        document.getElementById("result-count").textContent = "顯示 " + list.length + " 筆";
        var container = document.getElementById("notes-list");
        var empty = document.getElementById("notes-empty");
        if (list.length === 0) {
          container.innerHTML = "";
          empty.classList.remove("hidden");
          return;
        }
        empty.classList.add("hidden");
        container.innerHTML = list.map(function (n) {
          var sampleHtml = n.isSample ? '<span class="badge b-sample">[範例]</span>' : "";
          var chainHtml = n.transmission ? '<div class="chain-bar"><strong>傳導鏈：</strong>' + esc(n.transmission) + '</div>' : "";
          var falsifyHtml = n.falsification ? '<div class="falsify-bar"><strong>推翻條件：</strong>' + esc(n.falsification) + '</div>' : "";
          var tickersHtml = (n.tickers || []).slice(0, 5).map(function (tk) { return '<span class="m-chip ticker">' + esc(tk) + '</span>'; }).join("");
          var assetsHtml = (n.assets || []).slice(0, 4).map(function (a) { return '<span class="m-chip asset">' + esc(a) + '</span>'; }).join("");
          var tagsHtml = (n.tags || []).slice(0, 4).map(function (t) { return '<span class="m-chip">' + esc(t) + '</span>'; }).join("");
          return '<article class="card" data-note-id="' + esc(n.id) + '" tabindex="0" role="button">'
            + '<div class="card-top"><div class="badges"><span class="badge ' + typeBadgeClass(n.type) + '">' + esc(n.type) + '</span>' + sampleHtml + '</div><span class="date-text">' + esc(n.date) + '</span></div>'
            + '<h3 class="card-title">' + esc(n.title) + '</h3>'
            + '<p class="card-summary">' + esc(n.summary) + '</p>'
            + chainHtml
            + falsifyHtml
            + '<div class="meta-tags">' + tickersHtml + assetsHtml + tagsHtml + '</div>'
            + '<div class="card-foot"><span>' + esc(n.status) + '</span><span class="card-cta">展開全文 →</span></div>'
            + '</article>';
        }).join("");

        container.querySelectorAll(".card").forEach(function (card) {
          card.addEventListener("click", function () { openNote(card.getAttribute("data-note-id")); });
          card.addEventListener("keydown", function (e) {
            if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openNote(card.getAttribute("data-note-id")); }
          });
        });
      }

      function renderOutputs() {
        var container = document.getElementById("outputs-list");
        var empty = document.getElementById("outputs-empty");
        if (DATA.outputs.length === 0) {
          container.innerHTML = "";
          empty.classList.remove("hidden");
          return;
        }
        empty.classList.add("hidden");
        container.innerHTML = DATA.outputs.map(function (o) {
          var sampleHtml = o.isSample ? '<span class="badge b-sample">[範例]</span>' : "";
          var checks = [
            o.hasChecklist ? '<span class="m-chip">✓ 驗證清單</span>' : "",
            o.hasBearTest ? '<span class="m-chip">✓ 空方壓測</span>' : "",
            o.hasOptions ? '<span class="m-chip">✓ 策略選項</span>' : ""
          ].join("");
          var chainHtml = o.transmission ? '<div class="chain-bar"><strong>傳導鏈：</strong>' + esc(o.transmission) + '</div>' : "";
          var falsifyHtml = o.falsification ? '<div class="falsify-bar"><strong>失效警示：</strong>' + esc(o.falsification) + '</div>' : "";
          var tickersHtml = (o.tickers || []).slice(0, 6).map(function (tk) { return '<span class="m-chip ticker">' + esc(tk) + '</span>'; }).join("");
          var assetsHtml = (o.assets || []).slice(0, 4).map(function (a) { return '<span class="m-chip asset">' + esc(a) + '</span>'; }).join("");
          return '<article class="card" data-out-id="' + esc(o.id) + '" tabindex="0" role="button">'
            + '<div class="card-top"><div class="badges"><span class="badge b-done">策略報告</span><span class="badge b-fw">' + esc(o.version) + '</span>' + sampleHtml + '</div><span class="date-text">' + esc(o.date) + '</span></div>'
            + '<h3 class="card-title">' + esc(o.title) + '</h3>'
            + '<p class="card-summary">' + esc(o.summary) + '</p>'
            + chainHtml + falsifyHtml
            + '<div class="meta-tags">' + tickersHtml + assetsHtml + checks + '</div>'
            + '<div class="card-foot"><span>' + esc(o.status) + '</span><span class="card-cta">離線閱讀全文 →</span></div>'
            + '</article>';
        }).join("");

        container.querySelectorAll(".card").forEach(function (card) {
          card.addEventListener("click", function () { openOutput(card.getAttribute("data-out-id")); });
          card.addEventListener("keydown", function (e) {
            if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openOutput(card.getAttribute("data-out-id")); }
          });
        });
      }

      function renderWhiteboards() {
        var container = document.getElementById("wb-list");
        var empty = document.getElementById("wb-empty");
        if (DATA.whiteboards.length === 0) {
          container.innerHTML = "";
          empty.classList.remove("hidden");
          return;
        }
        empty.classList.add("hidden");
        container.innerHTML = DATA.whiteboards.map(function (w) {
          var isDone = w.status === "completed";
          var stBadge = isDone ? '<span class="badge b-done">已完成 ' + esc(w.version) + '</span>' : '<span class="badge b-pending">待擴寫 ' + esc(w.version) + '</span>';
          var sampleHtml = w.isSample ? '<span class="badge b-sample">[範例]</span>' : "";
          var assetsHtml = (w.assets || []).map(function (a) { return '<span class="m-chip asset">' + esc(a) + '</span>'; }).join("");
          var tickersHtml = (w.tickers || []).map(function (t) { return '<span class="m-chip ticker">' + esc(t) + '</span>'; }).join("");
          var preview = w.bodyText.length > 180 ? w.bodyText.slice(0, 180) + "…" : w.bodyText;
          var cta = isDone && w.lastOutputId ? '跳轉策略報告 →' : '檢視骨架 →';
          return '<article class="card" data-wb-id="' + esc(w.id) + '" tabindex="0" role="button">'
            + '<div class="card-top"><div class="badges">' + stBadge + sampleHtml + '</div><span class="date-text">更新 ' + esc(w.updated) + '</span></div>'
            + '<h3 class="card-title">' + esc(w.title) + '</h3>'
            + '<p class="card-summary" style="white-space:pre-line">' + esc(preview) + '</p>'
            + '<div class="meta-tags">' + tickersHtml + assetsHtml + '</div>'
            + '<div class="card-foot"><span>' + esc(w.filename) + '</span><span class="card-cta">' + cta + '</span></div>'
            + '</article>';
        }).join("");

        container.querySelectorAll(".card").forEach(function (card) {
          card.addEventListener("click", function () {
            var wb = DATA.whiteboards.find(function (x) { return x.id === card.getAttribute("data-wb-id"); });
            if (!wb) return;
            if (wb.status === "completed" && wb.lastOutputId && DATA.outputs.some(function (o) { return o.id === wb.lastOutputId; })) {
              openOutput(wb.lastOutputId);
            } else {
              openWhiteboard(wb);
            }
          });
        });
      }

      function showDrawer(badgesHtml, title, bodyHtml) {
        document.getElementById("drawer-badges").innerHTML = badgesHtml;
        document.getElementById("drawer-title").textContent = title;
        var body = document.getElementById("drawer-body");
        body.innerHTML = bodyHtml;
        body.scrollTop = 0;
        document.getElementById("modal-backdrop").classList.add("open");
        document.body.style.overflow = "hidden";
      }

      function closeDrawer() {
        document.getElementById("modal-backdrop").classList.remove("open");
        document.body.style.overflow = "";
      }

      function openNote(id) {
        var n = DATA.notes.find(function (x) { return x.id === id; });
        if (!n) return;
        var badges = '<span class="badge ' + typeBadgeClass(n.type) + '">' + esc(n.type) + '</span>'
          + (n.isSample ? '<span class="badge b-sample">[範例]</span>' : "")
          + '<span class="badge b-fw">' + esc(n.date) + '</span>';
        var actions = [];
        if (n.driveUrl) actions.push('<a class="action-link" href="' + esc(n.driveUrl) + '" target="_blank" rel="noopener noreferrer">開啟 Google Drive 原檔 ↗</a>');
        if (n.sourceUrl) actions.push('<a class="action-link" href="' + esc(n.sourceUrl) + '" target="_blank" rel="noopener noreferrer">外部來源連結 ↗</a>');
        var actionsHtml = actions.length ? '<div class="drawer-actions">' + actions.join("") + '</div>' : "";
        var metaCards = (n.transmission ? '<div class="chain-bar" style="margin-bottom:8px"><strong>跨資產傳導鏈：</strong>' + esc(n.transmission) + '</div>' : "")
          + (n.falsification ? '<div class="falsify-bar" style="margin-bottom:12px"><strong>最值得記住與推翻條件：</strong>' + esc(n.falsification) + '</div>' : "");
        var tagsStrip = '<div class="meta-tags" style="margin-bottom:14px">'
          + (n.tickers || []).map(function (tk) { return '<span class="m-chip ticker">' + esc(tk) + '</span>'; }).join("")
          + (n.assets || []).map(function (a) { return '<span class="m-chip asset">' + esc(a) + '</span>'; }).join("")
          + (n.tags || []).map(function (t) { return '<span class="m-chip">' + esc(t) + '</span>'; }).join("")
          + '</div>';
        showDrawer(badges, n.title, actionsHtml + metaCards + tagsStrip + "<hr>" + n.bodyHtml);
      }

      function openOutput(id) {
        var o = DATA.outputs.find(function (x) { return x.id === id; });
        if (!o) return;
        var badges = '<span class="badge b-done">策略報告</span>'
          + '<span class="badge b-fw">' + esc(o.version) + '</span>'
          + (o.isSample ? '<span class="badge b-sample">[範例]</span>' : "")
          + '<span class="badge b-fw">' + esc(o.date) + '</span>';
        var actions = [];
        if (o.driveUrl) actions.push('<a class="action-link" href="' + esc(o.driveUrl) + '" target="_blank" rel="noopener noreferrer">開啟 Drive 完整備份 ↗</a>');
        var actionsHtml = actions.length ? '<div class="drawer-actions">' + actions.join("") + '</div>' : "";
        var metaCards = (o.transmission ? '<div class="chain-bar" style="margin-bottom:8px"><strong>跨資產傳導鏈：</strong>' + esc(o.transmission) + '</div>' : "")
          + (o.falsification ? '<div class="falsify-bar" style="margin-bottom:12px"><strong>核心失效／停損警示：</strong>' + esc(o.falsification) + '</div>' : "");
        var tagsStrip = '<div class="meta-tags" style="margin-bottom:12px">'
          + (o.tickers || []).map(function (tk) { return '<span class="m-chip ticker">' + esc(tk) + '</span>'; }).join("")
          + (o.assets || []).map(function (a) { return '<span class="m-chip asset">' + esc(a) + '</span>'; }).join("")
          + (o.tags || []).map(function (t) { return '<span class="m-chip">' + esc(t) + '</span>'; }).join("")
          + '</div>';
        showDrawer(badges, o.title, actionsHtml + metaCards + tagsStrip + "<hr>" + o.bodyHtml);
      }

      function openWhiteboard(w) {
        var isDone = w.status === "completed";
        var badges = (isDone ? '<span class="badge b-done">已完成 ' + esc(w.version) + '</span>' : '<span class="badge b-pending">待擴寫 ' + esc(w.version) + '</span>')
          + (w.isSample ? '<span class="badge b-sample">[範例]</span>' : "");
        var actions = w.driveUrl ? '<div class="drawer-actions"><a class="action-link" href="' + esc(w.driveUrl) + '" target="_blank" rel="noopener noreferrer">開啟 Drive 白板檔 ↗</a></div>' : "";
        showDrawer(badges, w.title, actions + w.bodyHtml);
      }

      // Event bindings
      document.querySelectorAll(".tab-btn").forEach(function (btn) {
        btn.addEventListener("click", function () {
          state.tab = btn.getAttribute("data-tab");
          document.querySelectorAll(".tab-btn").forEach(function (b) {
            var active = b === btn;
            b.classList.toggle("active", active);
            b.setAttribute("aria-selected", active ? "true" : "false");
          });
          document.getElementById("pane-notes").classList.toggle("hidden", state.tab !== "notes");
          document.getElementById("pane-outputs").classList.toggle("hidden", state.tab !== "outputs");
          document.getElementById("pane-whiteboards").classList.toggle("hidden", state.tab !== "whiteboards");
        });
      });

      document.querySelectorAll(".scope-pill").forEach(function (btn) {
        btn.addEventListener("click", function () {
          state.scope = btn.getAttribute("data-scope");
          document.querySelectorAll(".scope-pill").forEach(function (b) { b.classList.toggle("active", b === btn); });
          renderNotes();
        });
      });

      document.getElementById("search-input").addEventListener("input", function (e) {
        state.query = e.target.value;
        renderNotes();
      });

      document.getElementById("reset-filters").addEventListener("click", function () {
        state.query = "";
        state.types.clear();
        state.assets.clear();
        state.tags.clear();
        document.getElementById("search-input").value = "";
        renderFilterChips();
        renderNotes();
        toast("已清除所有篩選條件");
      });

      document.getElementById("toggle-filters-btn").addEventListener("click", function (e) {
        state.filtersOpen = !state.filtersOpen;
        document.getElementById("advanced-filters").classList.toggle("hidden", !state.filtersOpen);
        e.target.textContent = state.filtersOpen ? "收合篩選條件" : "展開篩選條件";
      });

      document.getElementById("copy-wb-btn").addEventListener("click", function () {
        var text = DATA.whiteboardTemplate;
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () {
            toast("已複製 [白板] 範本");
          }).catch(function () { fallbackCopy(text); });
        } else {
          fallbackCopy(text);
        }
      });

      function fallbackCopy(text) {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand("copy"); toast("已複製 [白板] 範本"); }
        catch (err) { toast("複製失敗，請長按手動複製"); }
        document.body.removeChild(ta);
      }

      document.getElementById("drawer-close").addEventListener("click", closeDrawer);
      document.getElementById("modal-backdrop").addEventListener("click", function (e) {
        if (e.target === e.currentTarget) closeDrawer();
      });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") closeDrawer();
      });

      applyTheme();
      initMeta();
      renderFilterChips();
      renderNotes();
      renderOutputs();
      renderWhiteboards();
    })();
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="建置投資交易研究檢視台 index.html 與 index.md")
    parser.add_argument("--processed-dir", required=True, help="02_Processed_整理資料 本地目錄")
    parser.add_argument("--whiteboard-dir", required=True, help="04_Whiteboard_白板組織 本地目錄")
    parser.add_argument("--outputs-dir", required=True, help="05_Outputs_結論與策略 本地目錄")
    parser.add_argument("--template-whiteboard", default="", help="template_whiteboard.md 路徑")
    parser.add_argument("--out-html", required=True, help="輸出 HTML 路徑")
    parser.add_argument("--out-index-md", required=True, help="輸出 index.md 路徑")
    args = parser.parse_args()

    now_tpe = datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M 台灣時間")
    notes = _load_notes(Path(args.processed_dir))
    outputs = _load_outputs(Path(args.outputs_dir))
    whiteboards = _load_whiteboards(Path(args.whiteboard_dir))
    wb_template = _load_whiteboard_template(Path(args.template_whiteboard) if args.template_whiteboard else None)

    payload = {
        "generatedAt": now_tpe,
        "notes": notes,
        "outputs": outputs,
        "whiteboards": whiteboards,
        "whiteboardTemplate": wb_template,
    }

    html_out = HTML_TEMPLATE.replace("__DASHBOARD_JSON__", safe_json_for_script(payload))
    out_html = Path(args.out_html)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_out, encoding="utf-8")

    index_md = _build_index_md(now_tpe, notes, outputs, whiteboards)
    out_md = Path(args.out_index_md)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(index_md, encoding="utf-8")

    print(
        f"建置完成：{out_html} ({out_html.stat().st_size/1024:.1f} KB)｜"
        f"筆記 {len(notes)} 筆｜報告 {len(outputs)} 篇｜白板 {len(whiteboards)} 份"
    )


if __name__ == "__main__":
    main()
