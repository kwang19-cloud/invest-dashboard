#!/usr/bin/env python3
"""建置「投資交易決策座艙」單檔離線響應式 HTML 與 index.md 索引總表（三層架構）。"""

from __future__ import annotations

import argparse
import json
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

LIGHT_LABEL_DEFAULT = {
    "green": "綠燈順風",
    "yellow": "黃燈警戒",
    "red": "紅燈防禦",
}


def _to_str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if isinstance(val, str) and val.strip():
        return [p.strip() for p in re.split(r"[,、，]", val) if p.strip()]
    return []


def _date_sort_key(date_str: str) -> int:
    return int(date_str.replace("-", "")) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str) else 0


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
        superseded_by = str(meta.get("superseded_by") or "")
        linked_theme = str(meta.get("linked_theme") or "")
        is_historical = status == "歷史快照" or bool(superseded_by)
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
                "isHistorical": is_historical,
                "supersededBy": superseded_by,
                "linkedTheme": linked_theme,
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
                    [
                        title,
                        summary,
                        ntype,
                        status,
                        " ".join(assets),
                        " ".join(tags),
                        " ".join(tickers),
                        transmission,
                        falsification,
                        re.sub(r"\s+", " ", body[:4000]),
                    ]
                ).lower(),
            }
        )

    notes.sort(
        key=lambda x: (
            0 if (x["type"] != "背景框架" and not x["isHistorical"]) else (1 if x["isHistorical"] else 2),
            -_date_sort_key(x["date"]),
            TYPE_ORDER.get(x["type"], 9),
            x["title"],
        )
    )
    return notes


def _load_outputs_and_themes(outputs_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    themes: list[dict[str, Any]] = []
    outputs: list[dict[str, Any]] = []
    if not outputs_dir.exists():
        return themes, outputs

    for path in sorted(outputs_dir.glob("*.md")):
        if path.name.lower().startswith("ic_"):
            continue
        raw = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        kind = str(meta.get("kind") or "")
        is_theme = kind == "living_theme" or path.name.lower().startswith("theme_")

        title = str(meta.get("title") or path.stem)
        date = str(meta.get("date") or "")
        updated = str(meta.get("updated") or date)
        version = str(meta.get("version") or "v1")
        assets = _to_str_list(meta.get("assets")) or ["跨資產"]
        tags = _to_str_list(meta.get("tags"))
        tickers = _to_str_list(meta.get("tickers"))
        transmission = str(meta.get("transmission") or "")
        falsification = str(meta.get("falsification") or "")
        summary = _extract_summary(body, str(meta.get("summary") or ""))
        drive_url = str(meta.get("drive_url") or meta.get("drive_archive_url") or "")
        is_sample = bool(meta.get("is_sample", False)) or "[範例]" in title or "範例" in path.name

        if is_theme:
            risk_light = str(meta.get("risk_light") or "yellow").lower()
            if risk_light not in ("green", "yellow", "red"):
                risk_light = "yellow"
            theme_id = str(meta.get("theme_id") or path.stem)
            themes.append(
                {
                    "id": path.stem,
                    "themeId": theme_id,
                    "filename": path.name,
                    "title": title,
                    "date": date,
                    "updated": updated,
                    "version": version,
                    "stance": str(meta.get("stance") or "觀察追蹤中"),
                    "riskLight": risk_light,
                    "riskLightLabel": str(meta.get("risk_light_label") or LIGHT_LABEL_DEFAULT[risk_light]),
                    "assets": assets,
                    "tags": tags,
                    "tickers": tickers,
                    "tickersLong": _to_str_list(meta.get("tickers_long")),
                    "tickersWatch": _to_str_list(meta.get("tickers_watch")),
                    "tickersAvoid": _to_str_list(meta.get("tickers_avoid")),
                    "transmission": transmission,
                    "falsification": falsification,
                    "summary": summary,
                    "entryTriggers": _to_str_list(meta.get("entry_triggers")),
                    "exitTriggers": _to_str_list(meta.get("exit_triggers")),
                    "downsideRisks": _to_str_list(meta.get("downside_risks")),
                    "deltaLog": _to_str_list(meta.get("delta_log")),
                    "nextOptions": _to_str_list(meta.get("next_options")),
                    "evidenceFiles": _to_str_list(meta.get("evidence_files")),
                    "driveUrl": drive_url,
                    "isSample": is_sample,
                    "bodyHtml": markdown_to_html(body),
                }
            )
        else:
            status = str(meta.get("status") or "已完成")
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
                    "sourceWhiteboard": str(meta.get("source_whiteboard") or ""),
                    "hasChecklist": "假設驗證清單" in body,
                    "hasBearTest": "空方壓力測試" in body,
                    "hasOptions": "交易策略選項" in body,
                    "bodyHtml": markdown_to_html(body),
                    "searchText": " ".join([title, summary, " ".join(assets), " ".join(tags), " ".join(tickers), transmission, falsification]).lower(),
                }
            )

    themes.sort(key=lambda x: (-_date_sort_key(x["updated"]), x["title"]))
    outputs.sort(key=lambda x: (-_date_sort_key(x["date"]), x["title"]))
    return themes, outputs


def _load_ic_meetings(outputs_dir: Path) -> list[dict[str, Any]]:
    meetings: list[dict[str, Any]] = []
    if not outputs_dir.exists():
        return meetings
    for path in sorted(outputs_dir.glob("ic_*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"無法解析投委會 JSON {path.name}: {exc}") from exc
        if not isinstance(data, dict):
            continue
        item = dict(data)
        overall_light = str(item.get("overallLight") or "yellow").lower()
        if overall_light not in ("green", "yellow", "red"):
            overall_light = "yellow"
        item["overallLight"] = overall_light
        item.setdefault("overallLightLabel", LIGHT_LABEL_DEFAULT[overall_light])
        item.setdefault("dataAsOf", str(item.get("date") or ""))
        item.setdefault("driveUrl", "")
        item.setdefault("filename", path.name)

        md_path = path.with_suffix(".md")
        if md_path.exists():
            _, md_body = parse_frontmatter(md_path.read_text(encoding="utf-8"))
            item["fullReportHtml"] = markdown_to_html(md_body)
        else:
            item.setdefault("fullReportHtml", "")
        meetings.append(item)

    meetings.sort(key=lambda x: (-_date_sort_key(str(x.get("date") or "")), str(x.get("id") or "")), reverse=False)
    return meetings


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
        last_output = str(meta.get("last_output") or "")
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
                "assets": _to_str_list(meta.get("assets")),
                "tags": _to_str_list(meta.get("tags")),
                "tickers": _to_str_list(meta.get("tickers")),
                "lastOutput": last_output,
                "lastOutputId": Path(last_output).stem if last_output else "",
                "driveUrl": str(meta.get("drive_url") or ""),
                "isSample": is_sample,
                "bodyText": clean_body,
                "bodyHtml": markdown_to_html(clean_body),
            }
        )
    boards.sort(key=lambda x: (0 if x["status"] != "completed" else 1, -_date_sort_key(x["updated"]), x["title"]))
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
    themes: list[dict[str, Any]],
    notes: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    whiteboards: list[dict[str, Any]],
    ic_meetings: list[dict[str, Any]] | None = None,
) -> str:
    ic_list = ic_meetings or []
    latest_evidence = [n for n in notes if n["type"] != "背景框架" and not n["isHistorical"]]
    historical_notes = [n for n in notes if n["isHistorical"]]
    framework_notes = [n for n in notes if n["type"] == "背景框架"]
    pending_wb = [w for w in whiteboards if w["status"] != "completed"]

    lines = [
        "# 投資交易決策座艙｜索引總表（index.md）",
        "",
        f"> **最後更新（台灣時間）**：{generated_at}",
        f"> **統計**：投委會 **{len(ic_list)}** 期｜活主線 **{len(themes)}** 條｜最新證據 **{len(latest_evidence)}** 篇（歷史快照 **{len(historical_notes)}**／框架 **{len(framework_notes)}**）｜策略報告 **{len(outputs)}** 篇｜白板 **{len(whiteboards)}** 份（待擴寫 **{len(pending_wb)}**）",
        "",
        "---",
        "",
    ]
    if ic_list:
        latest_ic = ic_list[0]
        icon_ic = {"green": "🟢", "yellow": "🟡", "red": "🔴"}.get(latest_ic.get("overallLight", "yellow"), "🟡")
        lines.extend(
            [
                "## 零、跨資產投資委員會（Swarm IC）",
                "",
                f"### {icon_ic} 最新決議：{latest_ic.get('title', '')}（數據基準：{latest_ic.get('dataAsOf', '')}）",
                f"- **CIO 定調**：{latest_ic.get('cioStance', '')}",
                f"- **燈號標籤**：{latest_ic.get('overallLightLabel', '')}",
                "",
                "| 期次日期 | 標題 | 燈號 | 檔名 |",
                "| :--- | :--- | :---: | :--- |",
            ]
        )
        for ic in ic_list:
            ic_icon = {"green": "🟢", "yellow": "🟡", "red": "🔴"}.get(ic.get("overallLight", "yellow"), "🟡")
            lines.append(
                f"| {ic.get('date', '')} | {ic.get('title', '')} | {ic_icon} {ic.get('overallLightLabel', '')} | `{ic.get('filename', '')}` |"
            )
        lines.extend(["", "---", ""])

    lines.extend(
        [
            "## 一、決策座艙｜活躍跨資產主線（Living Theses）",
            "",
        ]
    )
    if themes:
        for t in themes:
            icon = {"green": "🟢", "yellow": "🟡", "red": "🔴"}.get(t["riskLight"], "🟡")
            lines.extend(
                [
                    f"### {icon} {t['title']}（{t['version']}｜更新 {t['updated']}）",
                    f"- **當前立場**：{t['stance']}",
                    f"- **風險燈號**：{t['riskLightLabel']}",
                    f"- **機會標的**：優先 `{', '.join(t['tickersLong'])}`｜驗證 `{', '.join(t['tickersWatch'])}`｜避開 `{', '.join(t['tickersAvoid'])}`",
                    f"- **跨資產傳導鏈**：{t['transmission']}",
                    f"- **失效條件**：{t['falsification']}",
                    "",
                ]
            )
    else:
        lines.append("（目前尚無活躍主線）")

    lines.extend(["## 二、單題策略報告（memo_*.md）", ""])
    if outputs:
        lines.append("| 日期 | 版本 | 報告標題 | 受影響資產 | 跨資產傳導鏈 | 檔名 |")
        lines.append("| :--- | :---: | :--- | :--- | :--- | :--- |")
        for o in outputs:
            lines.append(
                f"| {o['date']} | {o['version']} | {o['title']} | {'、'.join(o['assets'])} | {o['transmission']} | `{o['filename']}` |"
            )
    else:
        lines.append("（目前尚無單題策略報告，可從白板區發動步驟 C 產出）")

    lines.extend(["", "## 三、白板骨架追蹤（04_Whiteboard_白板組織）", ""])
    if whiteboards:
        lines.append("| 更新日 | 狀態 | 版本 | 白板標題 | 對應策略報告 | 檔名 |")
        lines.append("| :--- | :---: | :---: | :--- | :--- | :--- |")
        for w in whiteboards:
            st = "已完成" if w["status"] == "completed" else "待擴寫"
            out_ref = f"`{w['lastOutput']}`" if w["lastOutput"] else "—"
            lines.append(f"| {w['updated']} | {st} | {w['version']} | {w['title']} | {out_ref} | `{w['filename']}` |")
    else:
        lines.append("（目前尚無待處理白板骨架）")

    lines.extend(["", "## 四、最新證據與結論（已隱藏歷史快照與框架）", ""])
    lines.append("| 日期 | 類型 | 標題 | 關聯主線 | 資產 | 推翻／失效條件 |")
    lines.append("| :--- | :---: | :--- | :---: | :--- | :--- |")
    for n in latest_evidence:
        falsify = n["falsification"].replace("|", "／")
        lt = f"`{n['linkedTheme']}`" if n["linkedTheme"] else "—"
        lines.append(f"| {n['date']} | {n['type']} | {n['title']} | {lt} | {'、'.join(n['assets'])} | {falsify} |")

    if historical_notes:
        lines.extend(["", "## 五、歷史快照（已被新版整合）", ""])
        lines.append("| 日期 | 標題 | 取代檔案 |")
        lines.append("| :--- | :--- | :--- |")
        for n in historical_notes:
            lines.append(f"| {n['date']} | {n['title']} | `{n['supersededBy']}` |")

    lines.extend(["", "## 六、核心分析框架（常駐參考）", ""])
    lines.append("| 日期 | 框架標題 | 資產 | 檔名 |")
    lines.append("| :--- | :--- | :--- | :--- |")
    for n in framework_notes:
        lines.append(f"| {n['date']} | {n['title']} | {'、'.join(n['assets'])} | `{n['filename']}` |")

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
  <meta name="apple-mobile-web-app-title" content="投資決策座艙">
  <meta name="theme-color" content="#0f766e" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#0a1117" media="(prefers-color-scheme: dark)">
  <title>投資交易決策座艙</title>
  <style>
    :root {
      --bg: #f3f6f9;
      --surface: #ffffff;
      --surface-2: #eaf0f5;
      --surface-3: #dde6ee;
      --text: #0f172a;
      --text-2: #334155;
      --muted: #5b6b7f;
      --border: #d5e0ea;
      --accent: #0f766e;
      --accent-soft: #e6f5f3;
      --green: #047857;
      --green-soft: #ecfdf5;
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
      --shadow: 0 1px 4px rgba(15, 23, 42, 0.06), 0 8px 24px rgba(15, 23, 42, 0.04);
      --radius: 14px;
      --header-bg: rgba(243, 246, 249, 0.9);
    }
    @media (prefers-color-scheme: dark) {
      :root:not([data-theme="light"]) {
        --bg: #091016;
        --surface: #111b24;
        --surface-2: #172430;
        --surface-3: #203142;
        --text: #eef3f8;
        --text-2: #cbd5e1;
        --muted: #93a4b6;
        --border: #233344;
        --accent: #2dd4bf;
        --accent-soft: rgba(45, 212, 191, 0.14);
        --green: #34d399;
        --green-soft: rgba(52, 211, 153, 0.14);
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
        --shadow: 0 2px 14px rgba(0, 0, 0, 0.4);
        --header-bg: rgba(9, 16, 22, 0.9);
      }
    }
    :root[data-theme="dark"] {
      --bg: #091016;
      --surface: #111b24;
      --surface-2: #172430;
      --surface-3: #203142;
      --text: #eef3f8;
      --text-2: #cbd5e1;
      --muted: #93a4b6;
      --border: #233344;
      --accent: #2dd4bf;
      --accent-soft: rgba(45, 212, 191, 0.14);
      --green: #34d399;
      --green-soft: rgba(52, 211, 153, 0.14);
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
      --shadow: 0 2px 14px rgba(0, 0, 0, 0.4);
      --header-bg: rgba(9, 16, 22, 0.9);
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
      background: linear-gradient(135deg, #0f766e, #0369a1);
      display: flex;
      align-items: center;
      justify-content: center;
      color: #fff;
      font-weight: 800;
      font-size: 14px;
      flex-shrink: 0;
    }
    .brand-title { font-size: 16px; font-weight: 800; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .brand-sub { font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .topbar-actions {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-shrink: 0;
    }
    .yt-link-btn, .theme-btn {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      border-radius: 999px;
      padding: 6px 11px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      flex-shrink: 0;
      text-decoration: none;
      white-space: nowrap;
      transition: border-color 0.15s ease, background 0.15s ease;
    }
    .yt-link-btn:hover, .theme-btn:hover {
      background: var(--surface-2);
      border-color: var(--accent);
      text-decoration: none;
    }
    @media (max-width: 400px) {
      .yt-link-btn, .theme-btn { padding: 5px 8px; font-size: 11.5px; }
      .topbar-actions { gap: 4px; }
    }

    .container { max-width: 980px; margin: 0 auto; padding: 14px 14px 20px; }

    /* KPI */
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 14px;
    }
    @media (max-width: 560px) { .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    .kpi {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 10px 12px;
      box-shadow: var(--shadow);
    }
    .kpi-label { font-size: 11.5px; color: var(--muted); font-weight: 600; }
    .kpi-value { font-size: 22px; font-weight: 800; line-height: 1.25; margin-top: 2px; font-variant-numeric: tabular-nums; }
    .kpi-sub { font-size: 11px; color: var(--accent); margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

    /* 4 Segmented Tabs */
    .tabs {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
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
      font-size: 13px;
      font-weight: 700;
      padding: 9px 4px;
      border-radius: 9px;
      cursor: pointer;
      transition: all 0.16s ease;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .tab-btn.active {
      background: var(--surface);
      color: var(--accent);
      box-shadow: 0 1px 4px rgba(15, 23, 42, 0.12);
    }
    .tab-count { font-size: 11px; font-weight: 600; opacity: 0.8; }

    /* Cockpit Theme Card */
    .cockpit-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 18px 16px;
      box-shadow: var(--shadow);
      margin-bottom: 14px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }
    .cockpit-card.light-yellow { border-top: 4px solid #f59e0b; }
    .cockpit-card.light-green { border-top: 4px solid #10b981; }
    .cockpit-card.light-red { border-top: 4px solid #ef4444; }
    .cockpit-head { display: flex; flex-direction: column; gap: 7px; }
    .cockpit-title { font-size: 19px; font-weight: 850; line-height: 1.32; margin: 0; }
    .stance-strip {
      background: var(--accent-soft);
      color: var(--text);
      border-radius: 10px;
      padding: 9px 12px;
      font-size: 13.5px;
      font-weight: 700;
      border-left: 3.5px solid var(--accent);
    }
    .light-badge {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-size: 12px;
      font-weight: 750;
      padding: 3px 9px;
      border-radius: 999px;
    }
    .lb-yellow { background: var(--amber-soft); color: var(--amber); }
    .lb-green { background: var(--green-soft); color: var(--green); }
    .lb-red { background: var(--danger-soft); color: var(--danger); }

    .cockpit-block {
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px;
      background: var(--bg);
    }
    .block-title {
      font-size: 13px;
      font-weight: 800;
      color: var(--text);
      margin: 0 0 8px;
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .bucket-row { display: flex; flex-direction: column; gap: 7px; }
    .bucket { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; font-size: 12.5px; }
    .bucket-label { font-weight: 750; color: var(--muted); min-width: 68px; }
    .tk-pill {
      font-size: 12px;
      font-weight: 700;
      padding: 2.5px 8px;
      border-radius: 7px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }
    .tk-long { background: var(--green-soft); color: var(--green); border: 1px solid var(--green); }
    .tk-watch { background: var(--blue-soft); color: var(--blue); }
    .tk-avoid { background: var(--danger-soft); color: var(--danger); }

    .timing-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }
    @media (max-width: 680px) { .timing-grid { grid-template-columns: 1fr; } }
    .timing-box {
      border-radius: 12px;
      padding: 12px;
      border: 1px solid var(--border);
    }
    .timing-box.entry { background: var(--green-soft); border-color: rgba(16, 185, 129, 0.35); }
    .timing-box.exit { background: var(--danger-soft); border-color: rgba(239, 68, 68, 0.35); }
    .timing-box ul, .risk-list, .delta-list { margin: 0; padding-left: 18px; font-size: 13.5px; line-height: 1.55; color: var(--text); }
    .timing-box li, .risk-list li, .delta-list li { margin-bottom: 6px; }
    .timing-box li:last-child, .risk-list li:last-child, .delta-list li:last-child { margin-bottom: 0; }

    .option-list { display: flex; flex-direction: column; gap: 8px; }
    .option-item {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 11px;
      font-size: 13.5px;
      line-height: 1.48;
    }
    .copy-opt-btn {
      border: 1px solid var(--accent);
      background: var(--accent-soft);
      color: var(--accent);
      border-radius: 8px;
      padding: 6px 10px;
      font-size: 12px;
      font-weight: 750;
      cursor: pointer;
      white-space: nowrap;
      flex-shrink: 0;
    }

    .cockpit-cta-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      justify-content: space-between;
      padding-top: 6px;
      border-top: 1px dashed var(--border);
    }
    .primary-btn {
      border: none;
      background: var(--accent);
      color: #ffffff;
      border-radius: 10px;
      padding: 10px 14px;
      font-size: 13.5px;
      font-weight: 750;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    :root[data-theme="dark"] .primary-btn { color: #05201e; }
    @media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) .primary-btn { color: #05201e; } }
    .ghost-link {
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text-2);
      border-radius: 10px;
      padding: 9px 12px;
      font-size: 13px;
      font-weight: 700;
      text-decoration: none;
      cursor: pointer;
    }

    /* Evidence Controls */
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
    .scope-row, .chip-strip {
      display: flex;
      gap: 6px;
      overflow-x: auto;
      scrollbar-width: none;
      padding-bottom: 2px;
    }
    .scope-row { margin-top: 10px; }
    .scope-row::-webkit-scrollbar, .chip-strip::-webkit-scrollbar { display: none; }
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
    .scope-pill.active { background: var(--accent); border-color: var(--accent); color: #ffffff; }
    :root[data-theme="dark"] .scope-pill.active { color: #05201e; }
    @media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) .scope-pill.active { color: #05201e; } }

    .filter-group { margin-top: 10px; }
    .filter-label { font-size: 11px; font-weight: 700; color: var(--muted); letter-spacing: 0.04em; margin-bottom: 5px; }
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
    }
    .chip.selected { border-color: var(--accent); background: var(--accent-soft); color: var(--accent); font-weight: 700; }
    .filter-toggle-row { display: flex; align-items: center; justify-content: space-between; margin-top: 10px; font-size: 12.5px; color: var(--muted); }
    .link-btn { border: none; background: none; color: var(--accent); font-size: 12.5px; font-weight: 700; cursor: pointer; padding: 2px 4px; }

    /* Cards */
    .card-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
    @media (max-width: 720px) { .card-grid { grid-template-columns: 1fr; } }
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
    .card:hover { border-color: var(--accent); }
    .card.historical { opacity: 0.72; }
    .card-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
    .badges { display: flex; flex-wrap: wrap; gap: 5px; align-items: center; }
    .badge { display: inline-block; font-size: 11.5px; font-weight: 700; padding: 2.5px 8px; border-radius: 999px; line-height: 1.4; }
    .b-idea { background: var(--accent-soft); color: var(--accent); }
    .b-hypo { background: var(--blue-soft); color: var(--blue); }
    .b-event { background: var(--amber-soft); color: var(--amber); }
    .b-concl { background: var(--purple-soft); color: var(--purple); }
    .b-fw { background: var(--slate-soft); color: var(--slate); }
    .b-hist { background: var(--surface-3); color: var(--muted); }
    .b-linked { background: var(--green-soft); color: var(--green); border: 1px solid rgba(16, 185, 129, 0.35); cursor: pointer; }
    .b-sample { background: var(--amber-soft); color: var(--amber); border: 1px dashed var(--amber); }
    .b-done { background: var(--accent-soft); color: var(--accent); }
    .b-pending { background: var(--amber-soft); color: var(--amber); }
    .date-text { font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
    .card-title { font-size: 15.5px; font-weight: 750; line-height: 1.38; margin: 0; color: var(--text); }
    .card-summary { font-size: 13.5px; color: var(--text-2); line-height: 1.54; margin: 0; }
    .chain-bar { background: var(--accent-soft); border-left: 3px solid var(--accent); border-radius: 7px; padding: 7px 10px; font-size: 12.5px; color: var(--text); line-height: 1.45; }
    .chain-bar strong { color: var(--accent); }
    .falsify-bar { background: var(--danger-soft); border-left: 3px solid var(--danger); border-radius: 7px; padding: 7px 10px; font-size: 12.5px; color: var(--text); line-height: 1.45; }
    .falsify-bar strong { color: var(--danger); }
    .meta-tags { display: flex; flex-wrap: wrap; gap: 5px; margin-top: auto; padding-top: 2px; }
    .m-chip { font-size: 11.5px; padding: 2px 7px; border-radius: 6px; background: var(--surface-2); color: var(--text-2); font-weight: 500; }
    .m-chip.ticker { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-weight: 700; background: var(--surface-3); color: var(--text); }
    .m-chip.asset { background: var(--blue-soft); color: var(--blue); font-weight: 600; }
    .card-foot { display: flex; justify-content: space-between; align-items: center; font-size: 12px; color: var(--muted); padding-top: 6px; border-top: 1px dashed var(--border); }
    .card-cta { color: var(--accent); font-weight: 700; }

    /* Whiteboard Banner */
    .wb-banner { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 15px; margin-bottom: 14px; box-shadow: var(--shadow); display: flex; flex-direction: column; gap: 10px; }
    .wb-banner-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
    .wb-pre { background: var(--bg); border: 1px solid var(--border); border-radius: 10px; padding: 11px 12px; font-size: 13px; line-height: 1.6; white-space: pre-wrap; margin: 0; color: var(--text-2); }

    .empty { background: var(--surface); border: 1px dashed var(--border); border-radius: var(--radius); padding: 34px 18px; text-align: center; color: var(--muted); font-size: 14px; line-height: 1.65; }

    /* Drawer */
    .modal-backdrop { position: fixed; inset: 0; z-index: 60; background: rgba(9, 15, 22, 0.58); backdrop-filter: blur(4px); -webkit-backdrop-filter: blur(4px); display: none; align-items: flex-end; justify-content: center; }
    .modal-backdrop.open { display: flex; }
    @media (min-width: 720px) { .modal-backdrop.open { align-items: center; padding: 24px; } }
    .drawer { background: var(--surface); color: var(--text); width: 100%; max-width: 820px; max-height: 92vh; max-height: 92dvh; border-radius: 18px 18px 0 0; display: flex; flex-direction: column; overflow: hidden; box-shadow: 0 -8px 40px rgba(0, 0, 0, 0.28); }
    @media (min-width: 720px) { .drawer { border-radius: 18px; max-height: 88vh; } }
    .drawer-head { padding: 14px 16px 12px; border-bottom: 1px solid var(--border); display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-shrink: 0; }
    .drawer-title { font-size: 17.5px; font-weight: 800; line-height: 1.35; margin: 6px 0 0; }
    .close-btn { border: 1px solid var(--border); background: var(--surface-2); color: var(--text); width: 34px; height: 34px; border-radius: 999px; font-size: 18px; line-height: 1; cursor: pointer; flex-shrink: 0; }
    .drawer-body { padding: 16px 16px calc(28px + env(safe-area-inset-bottom)); overflow-y: auto; -webkit-overflow-scrolling: touch; font-size: 15.5px; line-height: 1.72; }
    .drawer-actions { display: flex; flex-wrap: wrap; gap: 7px; margin: 0 0 12px; }
    .action-link { display: inline-flex; align-items: center; gap: 5px; padding: 7px 11px; border-radius: 9px; border: 1px solid var(--border); background: var(--surface-2); color: var(--accent); text-decoration: none; font-size: 12.5px; font-weight: 700; cursor: pointer; }
    .drawer-body h1 { font-size: 20px; margin: 1.1em 0 0.5em; }
    .drawer-body h2 { font-size: 17.5px; margin: 1.4em 0 0.55em; padding-bottom: 5px; border-bottom: 2px solid var(--accent-soft); }
    .drawer-body h3 { font-size: 15.5px; margin: 1.1em 0 0.4em; color: var(--accent); }
    .drawer-body p { margin: 0 0 0.9em; }
    .drawer-body ul, .drawer-body ol { padding-left: 20px; margin: 0 0 0.9em; }
    .drawer-body li { margin-bottom: 0.4em; }
    .drawer-body blockquote { margin: 0 0 1em; padding: 10px 13px; background: var(--surface-2); border-left: 3px solid var(--accent); border-radius: 8px; color: var(--text-2); }
    .drawer-body code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.87em; padding: 1.5px 5px; border-radius: 5px; background: var(--surface-2); }
    .drawer-body hr { border: none; border-top: 1px solid var(--border); margin: 1.3em 0; }
    .table-wrap { overflow-x: auto; margin: 0 0 1em; border: 1px solid var(--border); border-radius: 10px; }
    table { width: 100%; border-collapse: collapse; font-size: 13.5px; min-width: 420px; }
    th, td { padding: 8px 9px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { background: var(--surface-2); font-weight: 700; }
    tr:last-child td { border-bottom: none; }

    /* Cross-Asset IC Card & Drawer */
    .ic-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-top: 4px solid var(--purple);
      border-radius: 16px;
      padding: 18px 16px;
      box-shadow: var(--shadow);
      margin-bottom: 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .ic-card.light-green { border-top-color: #10b981; }
    .ic-card.light-yellow { border-top-color: #f59e0b; }
    .ic-card.light-red { border-top-color: #ef4444; }
    .ic-head-row {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }
    .ic-eyebrow {
      font-size: 11.5px;
      font-weight: 800;
      letter-spacing: 0.04em;
      color: var(--purple);
    }
    .ic-title {
      font-size: 18px;
      font-weight: 850;
      line-height: 1.32;
      margin: 2px 0 0;
    }
    .ic-select {
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
      border-radius: 9px;
      padding: 6px 10px;
      font-size: 12.5px;
      font-weight: 700;
      cursor: pointer;
      max-width: 100%;
    }
    .ic-stance {
      background: var(--purple-soft);
      border-left: 3.5px solid var(--purple);
      border-radius: 10px;
      padding: 9px 12px;
      font-size: 13.5px;
      font-weight: 750;
      color: var(--text);
      line-height: 1.5;
    }
    .ic-two-col {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }
    @media (max-width: 680px) { .ic-two-col { grid-template-columns: 1fr; } }
    .ic-box {
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 11px 12px;
      background: var(--bg);
      font-size: 13px;
      line-height: 1.5;
    }
    .ic-box.consensus { background: var(--green-soft); border-color: rgba(16, 185, 129, 0.35); }
    .ic-box.dissent { background: var(--danger-soft); border-color: rgba(239, 68, 68, 0.35); }
    .ic-box ul { margin: 0; padding-left: 17px; }
    .ic-box li { margin-bottom: 5px; }
    .ic-box li:last-child { margin-bottom: 0; }
    .ic-watch-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
    }
    @media (max-width: 680px) { .ic-watch-grid { grid-template-columns: 1fr; } }
    .ic-watch-item {
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 9px 10px;
      background: var(--bg);
      font-size: 12.5px;
      line-height: 1.45;
    }
    .ic-watch-name { font-weight: 800; color: var(--text); margin-bottom: 3px; }
    .ic-watch-val { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; font-weight: 700; color: var(--accent); }
    .ic-watch-th { font-size: 11.5px; color: var(--amber); font-weight: 700; margin-top: 2px; }
    .ic-rec-strip {
      display: flex;
      flex-direction: column;
      gap: 6px;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
      background: var(--surface-2);
      font-size: 12.5px;
    }
    .ic-rec-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
    }
    .ic-pending-badge {
      font-size: 11px;
      font-weight: 750;
      padding: 2px 7px;
      border-radius: 999px;
      background: var(--amber-soft);
      color: var(--amber);
      border: 1px solid rgba(245, 158, 11, 0.4);
      white-space: nowrap;
    }
    .ic-approved-badge {
      font-size: 11px;
      font-weight: 750;
      padding: 2px 7px;
      border-radius: 999px;
      background: var(--green-soft);
      color: var(--green);
      border: 1px solid rgba(16, 185, 129, 0.4);
      white-space: nowrap;
    }
    .ic-section { margin: 0 0 18px; }
    .ic-section h3 { margin: 0 0 9px; font-size: 15.5px; color: var(--text); padding-bottom: 4px; border-bottom: 2px solid var(--accent-soft); }
    .ic-agent-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 9px;
    }
    @media (max-width: 720px) { .ic-agent-grid { grid-template-columns: 1fr; } }
    .ic-agent-card {
      border: 1px solid var(--border);
      border-radius: 11px;
      padding: 11px;
      background: var(--bg);
      font-size: 12.5px;
      line-height: 1.5;
    }
    .ic-agent-card h4 { margin: 4px 0 5px; font-size: 14px; }
    .ic-dir-pill {
      display: inline-block;
      font-size: 11px;
      font-weight: 750;
      padding: 2px 7px;
      border-radius: 999px;
      white-space: nowrap;
    }
    .ic-dir-negative { background: var(--danger-soft); color: var(--danger); }
    .ic-dir-positive { background: var(--green-soft); color: var(--green); }
    .ic-dir-mixed { background: var(--amber-soft); color: var(--amber); }
    .ic-dissent-card {
      border: 1px solid rgba(239, 68, 68, 0.35);
      background: var(--danger-soft);
      border-radius: 10px;
      padding: 10px 12px;
      margin-bottom: 8px;
      font-size: 13px;
      line-height: 1.5;
    }
    .ic-full-report {
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 10px 12px;
      background: var(--bg);
      margin-top: 14px;
    }
    .ic-full-report summary {
      font-size: 14px;
      font-weight: 800;
      cursor: pointer;
      color: var(--accent);
      padding: 4px 0;
    }
    .ic-full-report[open] summary { margin-bottom: 10px; border-bottom: 1px solid var(--border); padding-bottom: 8px; }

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
      box-shadow: 0 6px 20px rgba(0, 0, 0, 0.32);
    }
    .toast.show { opacity: 1; transform: translateX(-50%) translateY(0); }

    footer { max-width: 980px; margin: 18px auto 0; padding: 0 14px; text-align: center; font-size: 12px; color: var(--muted); }
    .hidden { display: none !important; }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <div class="brand-mark">PM</div>
        <div style="min-width:0">
          <div class="brand-title">投資交易決策座艙</div>
          <div class="brand-sub" id="updated-text">資料更新中…</div>
        </div>
      </div>
      <div class="topbar-actions">
        <a class="yt-link-btn" href="./yt-summary/" aria-label="前往 YT 頻道摘要閱讀器">📺 YT 摘要</a>
        <button type="button" class="theme-btn" id="theme-toggle" aria-label="切換深淺模式">🌓 自動</button>
      </div>
    </div>
  </header>

  <main class="container">
    <section class="kpi-grid" aria-label="決策總覽">
      <div class="kpi">
        <div class="kpi-label">活躍投資主線</div>
        <div class="kpi-value" id="kpi-themes">0</div>
        <div class="kpi-sub" id="kpi-themes-sub">—</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">最新焦點證據</div>
        <div class="kpi-value" id="kpi-evidence">0</div>
        <div class="kpi-sub" id="kpi-evidence-sub">已排除歷史快照與框架</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">單題策略報告</div>
        <div class="kpi-value" id="kpi-outputs">0</div>
        <div class="kpi-sub">步驟 C 深度備忘錄</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">白板追蹤</div>
        <div class="kpi-value" id="kpi-wb">0</div>
        <div class="kpi-sub" id="kpi-wb-sub">0 份待擴寫</div>
      </div>
    </section>

    <nav class="tabs" role="tablist" aria-label="功能分頁">
      <button type="button" class="tab-btn active" data-tab="cockpit" role="tab" aria-selected="true">決策座艙<span class="tab-count" id="tab-cnt-themes"></span></button>
      <button type="button" class="tab-btn" data-tab="outputs" role="tab" aria-selected="false">策略報告<span class="tab-count" id="tab-cnt-outputs"></span></button>
      <button type="button" class="tab-btn" data-tab="whiteboards" role="tab" aria-selected="false">白板追蹤<span class="tab-count" id="tab-cnt-wb"></span></button>
      <button type="button" class="tab-btn" data-tab="notes" role="tab" aria-selected="false">證據框架<span class="tab-count" id="tab-cnt-notes"></span></button>
    </nav>

    <!-- Tab 1: 決策座艙 -->
    <section id="pane-cockpit" role="tabpanel">
      <div id="ic-summary-wrap"></div>
      <div id="cockpit-list"></div>
    </section>

    <!-- Tab 2: 單題策略報告 -->
    <section id="pane-outputs" role="tabpanel" class="hidden">
      <div class="card-grid" id="outputs-list"></div>
      <div class="empty hidden" id="outputs-empty">目前尚未有單題策略報告（已清理先前的 [範例] CPO 測試檔）。<br>可在「白板追蹤」複製範本丟入 `00_Inbox_輸入區`，或點選「決策座艙」中的下一步研究選項展開深度報告。</div>
    </section>

    <!-- Tab 3: 白板追蹤 -->
    <section id="pane-whiteboards" role="tabpanel" class="hidden">
      <div class="wb-banner">
        <div class="wb-banner-head">
          <div>
            <div style="font-size:15.5px;font-weight:800;">手機快速新增 `[白板]` 骨架</div>
            <div style="font-size:12.5px;color:var(--muted);">貼進 Google Docs 或捷徑丟入 `00_Inbox_輸入區`，每週日 07:30 排程（或手動觸發時）會自動歸入白板區並評估對主線的影響。</div>
          </div>
          <button type="button" class="primary-btn" id="copy-wb-btn">📋 複製 [白板] 範本</button>
        </div>
        <pre class="wb-pre" id="wb-template-pre"></pre>
      </div>
      <div class="card-grid" id="wb-list"></div>
      <div class="empty hidden" id="wb-empty">目前尚無待擴寫白板骨架。</div>
    </section>

    <!-- Tab 4: 證據與框架庫 -->
    <section id="pane-notes" role="tabpanel" class="hidden">
      <div class="panel">
        <div class="search-row">
          <input type="search" id="search-input" class="search-input" placeholder="搜尋證據、Ticker、傳導鏈、標籤或內文…">
          <button type="button" id="reset-filters" class="clear-btn">清除</button>
        </div>

        <div class="scope-row" id="scope-row">
          <button type="button" class="scope-pill active" data-scope="latest">最新證據與結論</button>
          <button type="button" class="scope-pill" data-scope="all">全部（含歷史快照）</button>
          <button type="button" class="scope-pill" data-scope="framework">核心分析框架</button>
        </div>

        <div id="advanced-filters">
          <div class="filter-group">
            <div class="filter-label">受影響資產（跨資產篩選）</div>
            <div class="chip-strip" id="asset-chips"></div>
          </div>
          <div class="filter-group">
            <div class="filter-label">驅動主題標籤</div>
            <div class="chip-strip" id="tag-chips"></div>
          </div>
          <div class="filter-group">
            <div class="filter-label">資料類型</div>
            <div class="chip-strip" id="type-chips"></div>
          </div>
        </div>

        <div class="filter-toggle-row">
          <span id="result-count">顯示 0 筆</span>
          <button type="button" class="link-btn" id="toggle-filters-btn">收合篩選條件</button>
        </div>
      </div>

      <div class="card-grid" id="notes-list"></div>
      <div class="empty hidden" id="notes-empty">沒有符合篩選條件的底層證據或框架。</div>
    </section>
  </main>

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
    三層決策座艙：活躍主線 → 策略報告／白板 → 底層證據與框架。<br>
    已啟用 noindex 且零外部依賴，原始檔案保存於私密 Google Drive，不含個人部位金額亦不構成投資建議。
  </footer>

  <script id="dashboard-data" type="application/json">__DASHBOARD_JSON__</script>
  <script>
    (function () {
      "use strict";
      var DATA = JSON.parse(document.getElementById("dashboard-data").textContent);

      var state = {
        tab: "cockpit",
        scope: "latest",
        query: "",
        types: new Set(),
        assets: new Set(),
        tags: new Set(),
        filtersOpen: true,
        selectedIcId: "",
        theme: localStorage.getItem("invest-theme") || "auto"
      };

      function esc(str) {
        return String(str == null ? "" : str)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;");
      }

      function toast(msg) {
        var el = document.getElementById("toast");
        el.textContent = msg;
        el.classList.add("show");
        clearTimeout(toast._timer);
        toast._timer = setTimeout(function () { el.classList.remove("show"); }, 2200);
      }

      function copyText(text, successMsg) {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () { toast(successMsg); })
            .catch(function () { fallbackCopy(text, successMsg); });
        } else {
          fallbackCopy(text, successMsg);
        }
      }

      function fallbackCopy(text, successMsg) {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand("copy"); toast(successMsg); }
        catch (err) { toast("複製失敗，請長按手動複製"); }
        document.body.removeChild(ta);
      }

      function applyTheme() {
        var root = document.documentElement;
        var btn = document.getElementById("theme-toggle");
        if (state.theme === "dark") { root.setAttribute("data-theme", "dark"); btn.textContent = "🌙 深色"; }
        else if (state.theme === "light") { root.setAttribute("data-theme", "light"); btn.textContent = "☀️ 淺色"; }
        else { root.removeAttribute("data-theme"); btn.textContent = "🌓 自動"; }
      }

      document.getElementById("theme-toggle").addEventListener("click", function () {
        var order = ["auto", "dark", "light"];
        state.theme = order[(order.indexOf(state.theme) + 1) % order.length];
        localStorage.setItem("invest-theme", state.theme);
        applyTheme();
      });

      function switchTab(tabName) {
        state.tab = tabName;
        document.querySelectorAll(".tab-btn").forEach(function (b) {
          var active = b.getAttribute("data-tab") === tabName;
          b.classList.toggle("active", active);
          b.setAttribute("aria-selected", active ? "true" : "false");
        });
        document.getElementById("pane-cockpit").classList.toggle("hidden", tabName !== "cockpit");
        document.getElementById("pane-outputs").classList.toggle("hidden", tabName !== "outputs");
        document.getElementById("pane-whiteboards").classList.toggle("hidden", tabName !== "whiteboards");
        document.getElementById("pane-notes").classList.toggle("hidden", tabName !== "notes");
      }

      function typeBadgeClass(t) {
        if (t === "明確交易點子") return "b-idea";
        if (t === "待驗證假設") return "b-hypo";
        if (t === "催化劑事件") return "b-event";
        if (t === "市場結論") return "b-concl";
        return "b-fw";
      }

      function lightIcon(light) {
        if (light === "green") return "🟢";
        if (light === "red") return "🔴";
        return "🟡";
      }

      function initMeta() {
        var latestEv = DATA.notes.filter(function (n) { return n.type !== "背景框架" && !n.isHistorical; }).length;
        var histCount = DATA.notes.filter(function (n) { return n.isHistorical; }).length;
        var fwCount = DATA.notes.filter(function (n) { return n.type === "背景框架"; }).length;
        var pendingWb = DATA.whiteboards.filter(function (w) { return w.status !== "completed"; }).length;

        var yellowCnt = DATA.themes.filter(function (t) { return t.riskLight === "yellow"; }).length;
        var redCnt = DATA.themes.filter(function (t) { return t.riskLight === "red"; }).length;
        var lightSub = redCnt ? (redCnt + " 紅燈防禦") : (yellowCnt ? (yellowCnt + " 黃燈警戒") : "綠燈順風");

        document.getElementById("updated-text").textContent = "更新於 " + DATA.generatedAt;
        document.getElementById("kpi-themes").textContent = DATA.themes.length;
        document.getElementById("kpi-themes-sub").textContent = lightSub;
        document.getElementById("kpi-evidence").textContent = latestEv;
        document.getElementById("kpi-evidence-sub").textContent = "另含 " + histCount + " 快照 / " + fwCount + " 框架";
        document.getElementById("kpi-outputs").textContent = DATA.outputs.length;
        document.getElementById("kpi-wb").textContent = DATA.whiteboards.length;
        document.getElementById("kpi-wb-sub").textContent = pendingWb + " 份待擴寫";

        document.getElementById("tab-cnt-themes").textContent = " (" + DATA.themes.length + ")";
        document.getElementById("tab-cnt-outputs").textContent = " (" + DATA.outputs.length + ")";
        document.getElementById("tab-cnt-wb").textContent = " (" + DATA.whiteboards.length + ")";
        document.getElementById("tab-cnt-notes").textContent = " (" + DATA.notes.length + ")";
        document.getElementById("wb-template-pre").textContent = DATA.whiteboardTemplate;

        document.querySelectorAll(".scope-pill").forEach(function (btn) {
          var s = btn.getAttribute("data-scope");
          if (s === "latest") btn.textContent = "最新證據與結論（" + latestEv + "）";
          if (s === "all") btn.textContent = "全部（" + DATA.notes.length + "）";
          if (s === "framework") btn.textContent = "核心分析框架（" + fwCount + "）";
        });
      }

      function lightBadgeClass(light) {
        return light === "green" ? "lb-green" : (light === "red" ? "lb-red" : "lb-yellow");
      }

      function lightText(light) {
        if (light === "green") return "🟢 綠燈";
        if (light === "red") return "🔴 紅燈";
        return "🟡 黃燈";
      }

      function renderIcSummary() {
        var wrap = document.getElementById("ic-summary-wrap");
        if (!wrap) return;
        var meetings = Array.isArray(DATA.icMeetings) ? DATA.icMeetings : [];
        if (!meetings.length) { wrap.innerHTML = ""; return; }

        var selected = meetings.find(function (m) { return m.id === state.selectedIcId; }) || meetings[0];
        state.selectedIcId = selected.id;

        var selectHtml = '<select class="ic-select" id="ic-meeting-select" aria-label="切換投委會期次">'
          + meetings.map(function (m) {
              var sel = m.id === selected.id ? " selected" : "";
              return '<option value="' + esc(m.id) + '"' + sel + '>' + esc(m.date) + '｜' + esc(m.title) + '</option>';
            }).join("")
          + '</select>';

        var consItems = (selected.consensus || []).slice(0, 3).map(function (c) {
          return "<li>" + esc(c) + "</li>";
        }).join("");

        var dissItems = (selected.redTeamDissents || []).slice(0, 3).map(function (d) {
          return "<li><strong>" + esc(d.target || "紅隊質疑") + "：</strong>" + esc(d.risk || "") + "</li>";
        }).join("");

        var watchHtml = (selected.topWatchIndicators || []).slice(0, 3).map(function (w) {
          return '<div class="ic-watch-item">'
            + '<div class="ic-watch-name">' + esc(w.name) + '</div>'
            + '<div class="ic-watch-val">' + esc(w.current) + '</div>'
            + '<div class="ic-watch-th">警戒：' + esc(w.threshold) + '</div>'
            + '</div>';
        }).join("");

        var recHtml = (selected.themeLightRecommendations || []).map(function (r) {
          var st = r.approvalStatus || "待使用者確認";
          var bCls = String(st).indexOf("已核准") === 0 ? "ic-approved-badge" : "ic-pending-badge";
          return '<div class="ic-rec-row">'
            + '<span><strong>' + esc(r.theme) + '：</strong>' + lightText(r.currentLight) + ' → ' + lightText(r.recommendedLight) + '（' + esc(r.action) + '）</span>'
            + '<span class="' + bCls + '">' + esc(st) + '</span>'
            + '</div>';
        }).join("");

        var driveBtn = selected.driveUrl
          ? '<a class="ghost-link" href="' + esc(selected.driveUrl) + '" target="_blank" rel="noopener noreferrer">Drive 紀錄 ↗</a>'
          : "";

        wrap.innerHTML = '<article class="ic-card light-' + esc(selected.overallLight) + '">'
          + '<div class="ic-head-row">'
          + '<div style="min-width:0;flex:1">'
          + '<div class="ic-eyebrow">🏛️ 跨資產投資委員會（SWARM IC）</div>'
          + '<h2 class="ic-title">' + esc(selected.title) + '</h2>'
          + '<div class="badges" style="margin-top:6px">'
          + '<span class="light-badge ' + lightBadgeClass(selected.overallLight) + '">' + lightIcon(selected.overallLight) + ' ' + esc(selected.overallLightLabel || "") + '</span>'
          + '<span class="date-text">數據基準：' + esc(selected.dataAsOf || selected.date) + '</span>'
          + '</div>'
          + '</div>'
          + selectHtml
          + '</div>'
          + '<div class="ic-stance">CIO 定調：' + esc(selected.cioStance) + '</div>'
          + '<div class="ic-two-col">'
          + '<div class="ic-box consensus"><div class="block-title">🤝 委員會共識</div><ul>' + consItems + '</ul></div>'
          + '<div class="ic-box dissent"><div class="block-title">🛡️ 紅隊反方異議（保留不和稀泥）</div><ul>' + dissItems + '</ul></div>'
          + '</div>'
          + '<div><div class="block-title" style="margin-bottom:6px">📡 未來一週關鍵跨市場指標</div><div class="ic-watch-grid">' + watchHtml + '</div></div>'
          + (recHtml ? '<div class="ic-rec-strip"><div class="block-title" style="margin:0 0 2px">🚦 主線燈號與操作調整建議</div>' + recHtml + '</div>' : "")
          + '<div class="cockpit-cta-row">'
          + '<button type="button" class="primary-btn" id="open-ic-btn">展開 6 大決議與完整辯論紀錄 →</button>'
          + driveBtn
          + '</div>'
          + '</article>';

        var selEl = document.getElementById("ic-meeting-select");
        if (selEl) {
          selEl.addEventListener("change", function () {
            state.selectedIcId = selEl.value;
            renderIcSummary();
          });
        }
        var openBtn = document.getElementById("open-ic-btn");
        if (openBtn) {
          openBtn.addEventListener("click", function () { openIcMeeting(selected.id); });
        }
      }

      function openIcMeeting(id) {
        var meetings = Array.isArray(DATA.icMeetings) ? DATA.icMeetings : [];
        var ic = meetings.find(function (m) { return m.id === id; });
        if (!ic) return;

        var badges = '<span class="badge b-concl">Swarm IC</span>'
          + '<span class="light-badge ' + lightBadgeClass(ic.overallLight) + '">' + lightIcon(ic.overallLight) + ' ' + esc(ic.overallLightLabel || "") + '</span>'
          + '<span class="badge b-fw">基準 ' + esc(ic.dataAsOf || ic.date) + '</span>';

        var actions = ic.driveUrl
          ? '<div class="drawer-actions"><a class="action-link" href="' + esc(ic.driveUrl) + '" target="_blank" rel="noopener noreferrer">開啟 Google Drive 完整辯論紀錄 ↗</a></div>'
          : "";

        var stanceHtml = '<div class="ic-stance" style="margin-bottom:14px">CIO 定調：' + esc(ic.cioStance) + '</div>';

        // 1. marketViews
        var viewsHtml = '<div class="ic-section"><h3>1. 各市場核心觀點摘要</h3><div class="ic-agent-grid">'
          + (ic.marketViews || []).map(function (v) {
              var kd = (v.keyData || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("");
              var cat = (v.catalysts || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("");
              return '<div class="ic-agent-card">'
                + '<div class="card-top"><span class="light-badge ' + lightBadgeClass(v.light) + '">' + lightIcon(v.light) + ' ' + esc(v.agent || "") + '</span></div>'
                + '<h4>' + esc(v.role) + '</h4>'
                + '<p style="margin:0 0 6px;font-weight:700;color:var(--text)">' + esc(v.stance) + '</p>'
                + '<p style="margin:0 0 6px;color:var(--text-2)">' + esc(v.summary) + '</p>'
                + (kd ? '<div style="font-weight:750;margin-top:5px">關鍵數據</div><ul style="margin:3px 0 6px;padding-left:16px">' + kd + '</ul>' : "")
                + (cat ? '<div style="font-weight:750;margin-top:5px">1–3 個月催化劑</div><ul style="margin:3px 0 6px;padding-left:16px">' + cat + '</ul>' : "")
                + (v.falsification ? '<div class="falsify-bar" style="margin-top:6px"><strong>推翻條件：</strong>' + esc(v.falsification) + '</div>' : "")
                + '</div>';
            }).join("")
          + '</div></div>';

        // 2. crossAssetMatrix
        var matrixRows = (ic.crossAssetMatrix || []).map(function (row) {
          var dir = row.direction === "positive" ? "positive" : (row.direction === "negative" ? "negative" : "mixed");
          return '<tr><td><strong>' + esc(row.from) + '</strong></td><td><strong>' + esc(row.to) + '</strong></td>'
            + '<td><span class="ic-dir-pill ic-dir-' + dir + '">' + esc(row.impactLabel || row.direction) + '</span></td>'
            + '<td>' + esc(row.mechanism) + '</td></tr>';
        }).join("");
        var matrixHtml = '<div class="ic-section"><h3>2. 跨資產交互影響矩陣</h3><div class="table-wrap"><table>'
          + '<thead><tr><th>來源市場</th><th>影響市場</th><th>方向</th><th>傳導機制</th></tr></thead>'
          + '<tbody>' + matrixRows + '</tbody></table></div></div>';

        // 3. consensus vs redTeamDissents
        var consList = (ic.consensus || []).map(function (c) { return "<li>" + esc(c) + "</li>"; }).join("");
        var dissCards = (ic.redTeamDissents || []).map(function (d) {
          return '<div class="ic-dissent-card">'
            + '<div><strong>質詢對象：</strong>' + esc(d.target) + '</div>'
            + '<div style="margin-top:3px"><strong>盲點／風險：</strong>' + esc(d.risk) + '</div>'
            + '<div style="margin-top:3px;color:var(--text-2)"><strong>情境與警訊：</strong>' + esc(d.scenario) + '</div>'
            + '</div>';
        }).join("");
        var debateHtml = '<div class="ic-section"><h3>3. 委員會共識 vs. 反方風控紅隊異議</h3>'
          + '<div class="ic-box consensus" style="margin-bottom:10px"><div class="block-title">🤝 委員會共識</div><ul>' + consList + '</ul></div>'
          + '<div class="block-title">🛡️ 紅隊反方異議</div>' + dissCards
          + '</div>';

        // 4. topWatchIndicators
        var watchRows = (ic.topWatchIndicators || []).map(function (w) {
          return '<tr><td><strong>' + esc(w.name) + '</strong></td><td><code>' + esc(w.current) + '</code></td>'
            + '<td>' + esc(w.threshold) + '</td><td>' + esc(w.why) + '</td></tr>';
        }).join("");
        var watchHtml = '<div class="ic-section"><h3>4. 未來一週關鍵跨市場指標</h3><div class="table-wrap"><table>'
          + '<thead><tr><th>指標</th><th>最新讀值</th><th>警戒門檻</th><th>跨資產意義</th></tr></thead>'
          + '<tbody>' + watchRows + '</tbody></table></div></div>';

        // 5. coreTargets
        var targetRows = (ic.coreTargets || []).map(function (t) {
          return '<tr><td><code>' + esc(t.ticker) + '</code></td><td>' + esc(t.name) + '</td>'
            + '<td>' + esc(t.consensusBias) + '</td><td>' + esc(t.redTeamNote) + '</td><td>' + esc(t.focus) + '</td></tr>';
        }).join("");
        var targetHtml = '<div class="ic-section"><h3>5. 核心標的對照表</h3><div class="table-wrap"><table>'
          + '<thead><tr><th>代碼</th><th>標的</th><th>共識偏向</th><th>紅隊異議</th><th>觀察重點</th></tr></thead>'
          + '<tbody>' + targetRows + '</tbody></table></div></div>';

        // 6. themeLightRecommendations
        var recRows = (ic.themeLightRecommendations || []).map(function (r) {
          var st = r.approvalStatus || "待使用者確認";
          var bCls = String(st).indexOf("已核准") === 0 ? "ic-approved-badge" : "ic-pending-badge";
          return '<tr><td><strong>' + esc(r.theme) + '</strong></td>'
            + '<td>' + lightText(r.currentLight) + ' → ' + lightText(r.recommendedLight) + '</td>'
            + '<td>' + esc(r.action) + '</td><td>' + esc(r.reason) + '</td>'
            + '<td><span class="' + bCls + '">' + esc(st) + '</span></td></tr>';
        }).join("");
        var recHtml = '<div class="ic-section"><h3>6. 主線燈號與操作調整建議</h3><div class="table-wrap"><table>'
          + '<thead><tr><th>主線</th><th>燈號變化</th><th>建議動作</th><th>理由</th><th>核准狀態</th></tr></thead>'
          + '<tbody>' + recRows + '</tbody></table></div></div>';

        var fullReportHtml = ic.fullReportHtml
          ? '<details class="ic-full-report"><summary>📜 展開三輪完整辯論紀錄（Round 1 專家初稿／Round 2 交叉質詢與紅隊壓測／CIO 裁決）</summary>' + ic.fullReportHtml + '</details>'
          : "";

        showDrawer(badges, ic.title, actions + stanceHtml + viewsHtml + matrixHtml + debateHtml + watchHtml + targetHtml + recHtml + fullReportHtml);
      }

      function renderCockpit() {
        var el = document.getElementById("cockpit-list");
        if (!DATA.themes.length) {
          el.innerHTML = '<div class="empty">目前尚未建立活躍投資主線。</div>';
          return;
        }
        el.innerHTML = DATA.themes.map(function (t) {
          var lbClass = t.riskLight === "green" ? "lb-green" : (t.riskLight === "red" ? "lb-red" : "lb-yellow");
          var longPills = (t.tickersLong || []).map(function (x) { return '<span class="tk-pill tk-long">' + esc(x) + '</span>'; }).join("");
          var watchPills = (t.tickersWatch || []).map(function (x) { return '<span class="tk-pill tk-watch">' + esc(x) + '</span>'; }).join("");
          var avoidPills = (t.tickersAvoid || []).map(function (x) { return '<span class="tk-pill tk-avoid">' + esc(x) + '</span>'; }).join("");

          var entryLis = (t.entryTriggers || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("");
          var exitLis = (t.exitTriggers || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("");
          var riskLis = (t.downsideRisks || []).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("");
          var deltaLis = (t.deltaLog || []).slice(0, 3).map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("");

          var optsHtml = (t.nextOptions || []).map(function (opt, idx) {
            return '<div class="option-item"><span>' + esc(opt) + '</span>'
              + '<button type="button" class="copy-opt-btn" data-theme-title="' + esc(t.title) + '" data-opt="' + esc(opt) + '">複製指令</button></div>';
          }).join("");

          var driveBtn = t.driveUrl
            ? '<a class="ghost-link" href="' + esc(t.driveUrl) + '" target="_blank" rel="noopener noreferrer">Drive 備份 ↗</a>'
            : "";

          return '<article class="cockpit-card light-' + esc(t.riskLight) + '">'
            + '<div class="cockpit-head">'
            + '<div class="card-top"><div class="badges"><span class="light-badge ' + lbClass + '">' + lightIcon(t.riskLight) + ' ' + esc(t.riskLightLabel) + '</span><span class="badge b-fw">' + esc(t.version) + '</span></div><span class="date-text">更新 ' + esc(t.updated) + '</span></div>'
            + '<h2 class="cockpit-title">' + esc(t.title) + '</h2>'
            + '<div class="stance-strip">當前立場：' + esc(t.stance) + '</div>'
            + '<p class="card-summary">' + esc(t.summary) + '</p>'
            + '</div>'
            + '<div class="cockpit-block"><div class="block-title">🎯 投資機會與標的篩選</div><div class="bucket-row">'
            + (longPills ? '<div class="bucket"><span class="bucket-label">優先關注</span>' + longPills + '</div>' : "")
            + (watchPills ? '<div class="bucket"><span class="bucket-label">關鍵驗證</span>' + watchPills + '</div>' : "")
            + (avoidPills ? '<div class="bucket"><span class="bucket-label">風險避開</span>' + avoidPills + '</div>' : "")
            + '</div></div>'
            + '<div class="timing-grid">'
            + '<div class="timing-box entry"><div class="block-title">🟢 進場／加碼觸發</div><ul>' + entryLis + '</ul></div>'
            + '<div class="timing-box exit"><div class="block-title">🔴 減碼／失效停損</div><ul>' + exitLis + '</ul></div>'
            + '</div>'
            + '<div class="cockpit-block"><div class="block-title">🛡️ 下檔風險雷達與傳導鏈</div>'
            + '<div class="chain-bar" style="margin-bottom:9px"><strong>跨資產傳導：</strong>' + esc(t.transmission) + '</div>'
            + '<ul class="risk-list">' + riskLis + '</ul></div>'
            + (deltaLis ? '<div class="cockpit-block"><div class="block-title">🔄 增量更新日誌（Delta）</div><ul class="delta-list">' + deltaLis + '</ul></div>' : "")
            + '<div class="cockpit-block"><div class="block-title">💡 下一步深入研究（複製貼回對話啟動）</div><div class="option-list">' + optsHtml + '</div></div>'
            + '<div class="cockpit-cta-row">'
            + '<button type="button" class="primary-btn open-theme-btn" data-theme-id="' + esc(t.id) + '">閱讀完整主線分析與關聯證據 →</button>'
            + driveBtn
            + '</div>'
            + '</article>';
        }).join("");

        el.querySelectorAll(".open-theme-btn").forEach(function (btn) {
          btn.addEventListener("click", function () { openTheme(btn.getAttribute("data-theme-id")); });
        });
        el.querySelectorAll(".copy-opt-btn").forEach(function (btn) {
          btn.addEventListener("click", function () {
            var prompt = "針對【" + btn.getAttribute("data-theme-title") + "】請幫我深入研究：" + btn.getAttribute("data-opt");
            copyText(prompt, "已複製研究指令，貼回對話即可開始");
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

      function openTheme(id) {
        var t = DATA.themes.find(function (x) { return x.id === id; });
        if (!t) return;
        var lbClass = t.riskLight === "green" ? "lb-green" : (t.riskLight === "red" ? "lb-red" : "lb-yellow");
        var badges = '<span class="light-badge ' + lbClass + '">' + lightIcon(t.riskLight) + ' ' + esc(t.riskLightLabel) + '</span>'
          + '<span class="badge b-fw">' + esc(t.version) + '</span>';
        var actions = [];
        if (t.driveUrl) actions.push('<a class="action-link" href="' + esc(t.driveUrl) + '" target="_blank" rel="noopener noreferrer">開啟 Drive 主線檔 ↗</a>');
        (t.evidenceFiles || []).forEach(function (evId) {
          var found = DATA.notes.find(function (n) { return n.id === evId; });
          if (found) {
            actions.push('<button type="button" class="action-link jump-note-btn" data-note-id="' + esc(evId) + '">證據：' + esc(found.title.replace(/｜.*$/, "")) + '</button>');
          }
        });
        var actionsHtml = actions.length ? '<div class="drawer-actions">' + actions.join("") + '</div>' : "";
        var metaStrip = '<div class="chain-bar" style="margin-bottom:8px"><strong>傳導鏈：</strong>' + esc(t.transmission) + '</div>'
          + '<div class="falsify-bar" style="margin-bottom:12px"><strong>失效條件：</strong>' + esc(t.falsification) + '</div>';
        showDrawer(badges, t.title, actionsHtml + metaStrip + "<hr>" + t.bodyHtml);
        document.querySelectorAll("#drawer-body .jump-note-btn").forEach(function (b) {
          b.addEventListener("click", function () { openNote(b.getAttribute("data-note-id")); });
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
        function fill(id, items, counts, selSet, key) {
          document.getElementById(id).innerHTML = items.map(function (item) {
            var active = selSet.has(item) ? " selected" : "";
            return '<button type="button" class="chip' + active + '" data-kind="' + key + '" data-val="' + esc(item) + '">' + esc(item) + ' <span style="opacity:.65">' + counts[item] + '</span></button>';
          }).join("");
        }
        fill("asset-chips", facets.assets, facets.assetCounts, state.assets, "assets");
        fill("tag-chips", facets.tags, facets.tagCounts, state.tags, "tags");
        fill("type-chips", facets.types, facets.typeCounts, state.types, "types");

        document.querySelectorAll("#advanced-filters .chip").forEach(function (btn) {
          btn.addEventListener("click", function () {
            var setObj = state[btn.getAttribute("data-kind")];
            var val = btn.getAttribute("data-val");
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
          if (state.scope === "latest" && (n.type === "背景框架" || n.isHistorical)) return false;
          if (state.scope === "framework" && n.type !== "背景框架") return false;
          if (state.types.size > 0 && !state.types.has(n.type)) return false;
          if (state.assets.size > 0 && !n.assets.some(function (a) { return state.assets.has(a); })) return false;
          if (state.tags.size > 0 && !n.tags.some(function (t) { return state.tags.has(t); })) return false;
          if (q && n.searchText.indexOf(q) === -1) return false;
          return true;
        });
      }

      function renderNotes() {
        var list = matchNotes();
        document.getElementById("result-count").textContent = "顯示 " + list.length + " 筆";
        var container = document.getElementById("notes-list");
        var empty = document.getElementById("notes-empty");
        if (!list.length) { container.innerHTML = ""; empty.classList.remove("hidden"); return; }
        empty.classList.add("hidden");

        container.innerHTML = list.map(function (n) {
          var histBadge = n.isHistorical ? '<span class="badge b-hist">歷史快照</span>' : "";
          var linkedBadge = n.linkedTheme ? '<span class="badge b-linked jump-cockpit-badge" data-theme-ref="' + esc(n.linkedTheme) + '">已納入主線</span>' : "";
          var supersededNote = n.supersededBy ? '<div class="m-chip" style="background:var(--surface-3)">已被較新研判整合取代：' + esc(n.supersededBy) + '</div>' : "";
          var chainHtml = n.transmission ? '<div class="chain-bar"><strong>傳導鏈：</strong>' + esc(n.transmission) + '</div>' : "";
          var falsifyHtml = n.falsification ? '<div class="falsify-bar"><strong>推翻條件：</strong>' + esc(n.falsification) + '</div>' : "";
          var tickersHtml = (n.tickers || []).slice(0, 5).map(function (tk) { return '<span class="m-chip ticker">' + esc(tk) + '</span>'; }).join("");
          var assetsHtml = (n.assets || []).slice(0, 4).map(function (a) { return '<span class="m-chip asset">' + esc(a) + '</span>'; }).join("");
          return '<article class="card' + (n.isHistorical ? " historical" : "") + '" data-note-id="' + esc(n.id) + '" tabindex="0" role="button">'
            + '<div class="card-top"><div class="badges"><span class="badge ' + typeBadgeClass(n.type) + '">' + esc(n.type) + '</span>' + histBadge + linkedBadge + '</div><span class="date-text">' + esc(n.date) + '</span></div>'
            + '<h3 class="card-title">' + esc(n.title) + '</h3>'
            + '<p class="card-summary">' + esc(n.summary) + '</p>'
            + supersededNote + chainHtml + falsifyHtml
            + '<div class="meta-tags">' + tickersHtml + assetsHtml + '</div>'
            + '<div class="card-foot"><span>' + esc(n.status) + '</span><span class="card-cta">展開證據全文 →</span></div>'
            + '</article>';
        }).join("");

        container.querySelectorAll(".jump-cockpit-badge").forEach(function (b) {
          b.addEventListener("click", function (e) {
            e.stopPropagation();
            switchTab("cockpit");
          });
        });
        container.querySelectorAll(".card").forEach(function (card) {
          card.addEventListener("click", function () { openNote(card.getAttribute("data-note-id")); });
        });
      }

      function openNote(id) {
        var n = DATA.notes.find(function (x) { return x.id === id; });
        if (!n) return;
        var badges = '<span class="badge ' + typeBadgeClass(n.type) + '">' + esc(n.type) + '</span>'
          + (n.isHistorical ? '<span class="badge b-hist">歷史快照</span>' : "")
          + (n.linkedTheme ? '<span class="badge b-linked">已納入主線</span>' : "")
          + '<span class="badge b-fw">' + esc(n.date) + '</span>';
        var actions = [];
        if (n.driveUrl) actions.push('<a class="action-link" href="' + esc(n.driveUrl) + '" target="_blank" rel="noopener noreferrer">開啟 Google Drive 原檔 ↗</a>');
        if (n.sourceUrl) actions.push('<a class="action-link" href="' + esc(n.sourceUrl) + '" target="_blank" rel="noopener noreferrer">外部來源連結 ↗</a>');
        if (n.linkedTheme) {
          var th = DATA.themes.find(function (t) { return t.themeId === n.linkedTheme; });
          if (th) actions.push('<button type="button" class="action-link back-theme-btn" data-theme-id="' + esc(th.id) + '">← 回到主線：' + esc(th.title.replace(/｜.*$/, "")) + '</button>');
        }
        var metaCards = (n.transmission ? '<div class="chain-bar" style="margin-bottom:8px"><strong>跨資產傳導鏈：</strong>' + esc(n.transmission) + '</div>' : "")
          + (n.falsification ? '<div class="falsify-bar" style="margin-bottom:12px"><strong>最值得記住與推翻條件：</strong>' + esc(n.falsification) + '</div>' : "");
        showDrawer(badges, n.title, (actions.length ? '<div class="drawer-actions">' + actions.join("") + '</div>' : "") + metaCards + "<hr>" + n.bodyHtml);
        document.querySelectorAll("#drawer-body .back-theme-btn").forEach(function (b) {
          b.addEventListener("click", function () { openTheme(b.getAttribute("data-theme-id")); });
        });
      }

      function renderOutputs() {
        var container = document.getElementById("outputs-list");
        var empty = document.getElementById("outputs-empty");
        if (!DATA.outputs.length) { container.innerHTML = ""; empty.classList.remove("hidden"); return; }
        empty.classList.add("hidden");
        container.innerHTML = DATA.outputs.map(function (o) {
          var checks = [
            o.hasChecklist ? '<span class="m-chip">✓ 驗證清單</span>' : "",
            o.hasBearTest ? '<span class="m-chip">✓ 空方壓測</span>' : "",
            o.hasOptions ? '<span class="m-chip">✓ 策略選項</span>' : ""
          ].join("");
          return '<article class="card" data-out-id="' + esc(o.id) + '" tabindex="0" role="button">'
            + '<div class="card-top"><div class="badges"><span class="badge b-done">策略報告</span><span class="badge b-fw">' + esc(o.version) + '</span></div><span class="date-text">' + esc(o.date) + '</span></div>'
            + '<h3 class="card-title">' + esc(o.title) + '</h3>'
            + '<p class="card-summary">' + esc(o.summary) + '</p>'
            + (o.transmission ? '<div class="chain-bar"><strong>傳導鏈：</strong>' + esc(o.transmission) + '</div>' : "")
            + (o.falsification ? '<div class="falsify-bar"><strong>失效警示：</strong>' + esc(o.falsification) + '</div>' : "")
            + '<div class="meta-tags">' + checks + '</div>'
            + '<div class="card-foot"><span>' + esc(o.status) + '</span><span class="card-cta">離線閱讀全文 →</span></div>'
            + '</article>';
        }).join("");
        container.querySelectorAll(".card").forEach(function (card) {
          card.addEventListener("click", function () { openOutput(card.getAttribute("data-out-id")); });
        });
      }

      function openOutput(id) {
        var o = DATA.outputs.find(function (x) { return x.id === id; });
        if (!o) return;
        var actions = o.driveUrl ? '<div class="drawer-actions"><a class="action-link" href="' + esc(o.driveUrl) + '" target="_blank" rel="noopener noreferrer">開啟 Drive 完整備份 ↗</a></div>' : "";
        var meta = (o.transmission ? '<div class="chain-bar" style="margin-bottom:8px"><strong>傳導鏈：</strong>' + esc(o.transmission) + '</div>' : "")
          + (o.falsification ? '<div class="falsify-bar" style="margin-bottom:12px"><strong>失效警示：</strong>' + esc(o.falsification) + '</div>' : "");
        showDrawer('<span class="badge b-done">策略報告</span><span class="badge b-fw">' + esc(o.version) + '</span>', o.title, actions + meta + "<hr>" + o.bodyHtml);
      }

      function renderWhiteboards() {
        var container = document.getElementById("wb-list");
        var empty = document.getElementById("wb-empty");
        if (!DATA.whiteboards.length) { container.innerHTML = ""; empty.classList.remove("hidden"); return; }
        empty.classList.add("hidden");
        container.innerHTML = DATA.whiteboards.map(function (w) {
          var isDone = w.status === "completed";
          var stBadge = isDone ? '<span class="badge b-done">已完成 ' + esc(w.version) + '</span>' : '<span class="badge b-pending">待擴寫 ' + esc(w.version) + '</span>';
          var preview = w.bodyText.length > 180 ? w.bodyText.slice(0, 180) + "…" : w.bodyText;
          return '<article class="card" data-wb-id="' + esc(w.id) + '" tabindex="0" role="button">'
            + '<div class="card-top"><div class="badges">' + stBadge + '</div><span class="date-text">更新 ' + esc(w.updated) + '</span></div>'
            + '<h3 class="card-title">' + esc(w.title) + '</h3>'
            + '<p class="card-summary" style="white-space:pre-line">' + esc(preview) + '</p>'
            + '<div class="card-foot"><span>' + esc(w.filename) + '</span><span class="card-cta">檢視骨架 →</span></div>'
            + '</article>';
        }).join("");
        container.querySelectorAll(".card").forEach(function (card) {
          card.addEventListener("click", function () {
            var wb = DATA.whiteboards.find(function (x) { return x.id === card.getAttribute("data-wb-id"); });
            if (!wb) return;
            if (wb.status === "completed" && wb.lastOutputId && DATA.outputs.some(function (o) { return o.id === wb.lastOutputId; })) {
              openOutput(wb.lastOutputId);
            } else {
              var act = wb.driveUrl ? '<div class="drawer-actions"><a class="action-link" href="' + esc(wb.driveUrl) + '" target="_blank" rel="noopener noreferrer">開啟 Drive 白板檔 ↗</a></div>' : "";
              showDrawer('<span class="badge b-pending">' + esc(wb.version) + '</span>', wb.title, act + wb.bodyHtml);
            }
          });
        });
      }

      document.querySelectorAll(".tab-btn").forEach(function (btn) {
        btn.addEventListener("click", function () { switchTab(btn.getAttribute("data-tab")); });
      });
      document.querySelectorAll(".scope-pill").forEach(function (btn) {
        btn.addEventListener("click", function () {
          state.scope = btn.getAttribute("data-scope");
          document.querySelectorAll(".scope-pill").forEach(function (b) { b.classList.toggle("active", b === btn); });
          renderNotes();
        });
      });
      document.getElementById("search-input").addEventListener("input", function (e) { state.query = e.target.value; renderNotes(); });
      document.getElementById("reset-filters").addEventListener("click", function () {
        state.query = ""; state.types.clear(); state.assets.clear(); state.tags.clear();
        document.getElementById("search-input").value = "";
        renderFilterChips(); renderNotes(); toast("已清除所有篩選條件");
      });
      document.getElementById("toggle-filters-btn").addEventListener("click", function (e) {
        state.filtersOpen = !state.filtersOpen;
        document.getElementById("advanced-filters").classList.toggle("hidden", !state.filtersOpen);
        e.target.textContent = state.filtersOpen ? "收合篩選條件" : "展開篩選條件";
      });
      document.getElementById("copy-wb-btn").addEventListener("click", function () {
        copyText(DATA.whiteboardTemplate, "已複製 [白板] 範本");
      });
      document.getElementById("drawer-close").addEventListener("click", closeDrawer);
      document.getElementById("modal-backdrop").addEventListener("click", function (e) { if (e.target === e.currentTarget) closeDrawer(); });
      document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeDrawer(); });

      applyTheme();
      initMeta();
      renderIcSummary();
      renderCockpit();
      renderOutputs();
      renderWhiteboards();
      renderFilterChips();
      renderNotes();
    })();
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="建置三層投資交易決策座艙 index.html 與 index.md")
    parser.add_argument("--processed-dir", required=True, help="02_Processed_整理資料 本地目錄")
    parser.add_argument("--whiteboard-dir", required=True, help="04_Whiteboard_白板組織 本地目錄")
    parser.add_argument("--outputs-dir", required=True, help="05_Outputs_結論與策略 本地目錄")
    parser.add_argument("--template-whiteboard", default="", help="template_whiteboard.md 路徑")
    parser.add_argument("--out-html", required=True, help="輸出 HTML 路徑")
    parser.add_argument("--out-index-md", required=True, help="輸出 index.md 路徑")
    args = parser.parse_args()

    now_tpe = datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M 台灣時間")
    notes = _load_notes(Path(args.processed_dir))
    themes, outputs = _load_outputs_and_themes(Path(args.outputs_dir))
    ic_meetings = _load_ic_meetings(Path(args.outputs_dir))
    whiteboards = _load_whiteboards(Path(args.whiteboard_dir))
    wb_template = _load_whiteboard_template(Path(args.template_whiteboard) if args.template_whiteboard else None)

    payload = {
        "generatedAt": now_tpe,
        "icMeetings": ic_meetings,
        "themes": themes,
        "notes": notes,
        "outputs": outputs,
        "whiteboards": whiteboards,
        "whiteboardTemplate": wb_template,
    }

    html_out = HTML_TEMPLATE.replace("__DASHBOARD_JSON__", safe_json_for_script(payload))
    out_html = Path(args.out_html)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_out, encoding="utf-8")

    index_md = _build_index_md(now_tpe, themes, notes, outputs, whiteboards, ic_meetings)
    out_md = Path(args.out_index_md)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(index_md, encoding="utf-8")

    print(
        f"建置完成：{out_html} ({out_html.stat().st_size/1024:.1f} KB)｜"
        f"投委會 {len(ic_meetings)} 期｜活主線 {len(themes)} 條｜證據／框架 {len(notes)} 筆｜"
        f"策略報告 {len(outputs)} 篇｜白板 {len(whiteboards)} 份"
    )


if __name__ == "__main__":
    main()
