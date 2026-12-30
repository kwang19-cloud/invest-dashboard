#!/usr/bin/env python3
"""建置「YT-Summary 每日頻道摘要」暖紙感手機閱讀器靜態子站（純標準函式庫、零外部依賴）。"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from md_parser import _is_table_sep, _render_inline, _split_table_row, safe_json_for_script  # noqa: E402

DATE_MD_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")
DATE_HTML_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.html$")
EP_SPLIT_RE = re.compile(r"^#\s*🎬\s*(.+?)\s*$", re.MULTILINE)
TRANSCRIPT_HEAD_RE = re.compile(r"^\s*(?:[-*]\s+)?\*\*逐字稿\*\*[：:]?\s*(.*)$")
HR_RE = re.compile(r"^(-{3,}|\*{3,}|_{3,})$")
WEEKDAY_ZH = ["一", "二", "三", "四", "五", "六", "日"]


def weekday_label(date_str: str) -> str:
    """回傳 YYYY-MM-DD 對應的中文星期（如「週三」）。"""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return f"週{WEEKDAY_ZH[dt.weekday()]}"
    except ValueError:
        return ""


def clean_gdocs_md(raw_text: str) -> str:
    """清理 Google Docs 匯出 Markdown 的多餘反斜線轉義（100% 保留原文文字）。"""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith("\ufeff"):
        text = text[1:]
    # 清除行尾兩空白以外的異常不可見字元，但保留換行
    out_lines: list[str] = []
    in_fence = False
    for line in text.split("\n"):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            out_lines.append(line)
            continue
        if in_fence:
            out_lines.append(line)
            continue
        # 常見 Google Docs 匯出轉義：1\.、\[00:00\]、\|、\+、\-、\_、\:、\(、\)
        cleaned = re.sub(r"\\([.\[\]|+_:\-()])", r"\1", line)
        out_lines.append(cleaned)
    return "\n".join(out_lines)


def strip_md_inline(text: str) -> str:
    """將文字去除 Markdown 粗斜體與連結語法，僅留純文字（供搜尋索引與標題用）。"""
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    s = re.sub(r"\*\*|\*|__|`|~~", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_watch_badge(raw_watch: str) -> dict[str, str]:
    cleaned = strip_md_inline(raw_watch)
    icon = ""
    for emo in ("⚪", "🟡", "🔴", "🟢", "🔵"):
        if emo in cleaned:
            icon = emo
            break
    short = ""
    if "純聽" in cleaned:
        short = "純聽"
    elif "讀摘要" in cleaned:
        short = "讀摘要"
    elif "挑重點" in cleaned:
        short = "挑重點"
    elif "必看" in cleaned or "強烈建議" in cleaned or "看畫面" in cleaned or "建議看" in cleaned:
        short = "看畫面"
    else:
        tail = cleaned.replace(icon, "").strip()
        short = tail[:8] + ("…" if len(tail) > 8 else "") if tail else ""
    if not icon and not short:
        return {"icon": "", "short": "", "label": ""}
    if not icon:
        icon = "🎬"
    return {"icon": icon, "short": short, "label": f"{icon} {short}".strip()}


def _extract_episode_meta(title_raw: str, body: str, anchor: str) -> dict[str, Any]:
    title = strip_md_inline(title_raw)
    channel = "未標示頻道"
    speakers = ""
    duration = ""
    publish_date = ""
    video_url = ""
    watch = {"icon": "", "short": "", "label": ""}
    one_liner = ""

    head_lines = body.split("\n")[:25]
    for line in head_lines:
        s = line.strip()
        m = re.match(r"^[-*]\s+\*\*頻道名稱\*\*[：:]\s*(.+)$", s)
        if m:
            ch_clean = strip_md_inline(m.group(1))
            ch_clean = re.sub(r"[（(]\s*@[^）)｜|]+[｜|]\s*", "（", ch_clean)
            ch_clean = re.sub(r"\s*[（(]\s*@[^）)]+\s*[）)]", "", ch_clean).strip()
            channel = ch_clean or channel
            continue
        m = re.match(r"^[-*]\s+\*\*講者[／/]來賓\*\*[：:]\s*(.+)$", s)
        if m:
            speakers = strip_md_inline(m.group(1))
            continue
        m = re.match(r"^[-*]\s+\*\*影片長度\s*[｜|]\s*發布日期\*\*[：:]\s*([^｜|\n]+)[｜|]\s*(.+)$", s)
        if m:
            duration = strip_md_inline(m.group(1))
            publish_date = strip_md_inline(m.group(2))
            continue
        if "**影片長度**" in s:
            m_dur = re.search(r"\*\*影片長度\*\*[：:]\s*([^\s｜|]+)", s)
            if m_dur:
                duration = strip_md_inline(m_dur.group(1))
            m_pub = re.search(r"\*\*發布日期\*\*[：:]\s*([^｜|\n]+)", s)
            if m_pub:
                publish_date = strip_md_inline(m_pub.group(1))
            continue
        m = re.match(r"^[-*]\s+\*\*發布日期\*\*[：:]\s*(.+)$", s)
        if m and not publish_date:
            publish_date = strip_md_inline(m.group(1))
            continue
        if "原片連結" in s and not video_url:
            m_url = re.search(r"https?://(?:www\.)?(?:youtube\.com|youtu\.be)/[^\s)\]>\"']+", s)
            if m_url:
                video_url = m_url.group(0).rstrip(").,;、。")
            continue
        m = re.match(r"^[-*]\s+\*\*電腦觀看建議\*\*[：:]\s*(.+)$", s)
        if m:
            watch = _parse_watch_badge(m.group(1))
            continue

    if not video_url:
        m_url = re.search(r"https?://(?:www\.)?(?:youtube\.com|youtu\.be)/[^\s)\]>\"']+", "\n".join(head_lines))
        if m_url:
            video_url = m_url.group(0).rstrip(").,;、。")

    # 抽出「一句話核心」供主頁搜尋索引使用
    m_ol = re.search(r"^###\s+一句話核心\s*\n+(.+)$", body, re.MULTILINE)
    if m_ol:
        one_liner = strip_md_inline(m_ol.group(1))
    else:
        m_ol2 = re.search(r"^\s*[-*]\s+\*\*一句話核心\*\*[：:]\s*(.+)$", body, re.MULTILINE)
        if m_ol2:
            one_liner = strip_md_inline(m_ol2.group(1))
    if len(one_liner) > 160:
        one_liner = one_liner[:158] + "…"

    return {
        "anchor": anchor,
        "title": title,
        "channel": channel,
        "speakers": speakers,
        "duration": duration,
        "publishDate": publish_date,
        "videoUrl": video_url,
        "watchIcon": watch["icon"],
        "watchShort": watch["short"],
        "watchLabel": watch["label"],
        "oneLiner": one_liner,
    }


def _dedent_transcript_lines(lines: list[str]) -> list[str]:
    non_empty = [ln for ln in lines if ln.strip()]
    if not non_empty:
        return lines
    min_indent = min(len(ln) - len(ln.lstrip(" ")) for ln in non_empty)
    if min_indent <= 0:
        return lines
    return [ln[min_indent:] if len(ln) >= min_indent else ln.lstrip(" ") for ln in lines]


def render_yt_markdown(md_text: str, allow_transcript_fold: bool = True) -> str:
    """轉換 YT-Summary Markdown 為乾淨閱讀器 HTML，支援巢狀縮排清單與逐字稿折疊。"""
    cleaned = re.sub(r"<!--.*?-->", "", md_text.replace("\r\n", "\n"), flags=re.DOTALL)
    lines = cleaned.split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 偵測「逐字稿」標記並包裹為預設展開的 <details class="transcript-box" open>
        if allow_transcript_fold:
            t_match = TRANSCRIPT_HEAD_RE.match(line)
            if t_match:
                inline_rest = t_match.group(1).strip()
                ts_lines: list[str] = []
                if inline_rest:
                    ts_lines.append(inline_rest)
                i += 1
                while i < n:
                    nxt = lines[i]
                    ns = nxt.strip()
                    if (
                        HR_RE.fullmatch(ns)
                        or re.match(r"^#{1,4}\s+", ns)
                        or re.match(r"^\s*(?:[-*]\s+)?\*\*本段重點\*\*", nxt)
                        or re.match(r"^\s*(?:[-*]\s+)?\*\*小結\*\*", nxt)
                        or TRANSCRIPT_HEAD_RE.match(nxt)
                    ):
                        break
                    ts_lines.append(nxt)
                    i += 1
                dedented = _dedent_transcript_lines(ts_lines)
                ts_html = render_yt_markdown("\n".join(dedented), allow_transcript_fold=False)
                out.append(
                    '<details class="transcript-box" open>'
                    '<summary class="transcript-summary">'
                    '<span class="ts-title">🎙️ 完整逐字稿</span>'
                    '<span class="ts-hint">點此收合 / 展開</span>'
                    "</summary>"
                    f'<div class="transcript-body">{ts_html}</div>'
                    "</details>"
                )
                continue

        # 程式碼區塊
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            cls = f' class="lang-{html.escape(lang, quote=True)}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue

        # 水平線
        if HR_RE.fullmatch(stripped):
            out.append("<hr>")
            i += 1
            continue

        # 標題 H1-H4
        h_match = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if h_match:
            level = len(h_match.group(1))
            out.append(f"<h{level}>{_render_inline(h_match.group(2).strip())}</h{level}>")
            i += 1
            continue

        # GFM 表格
        if "|" in line and i + 1 < n and _is_table_sep(lines[i + 1]):
            headers = _split_table_row(line)
            sep_cells = _split_table_row(lines[i + 1])
            aligns = []
            for sc in sep_cells:
                if sc.startswith(":") and sc.endswith(":"):
                    aligns.append("center")
                elif sc.endswith(":"):
                    aligns.append("right")
                else:
                    aligns.append("left")
            thead = "<thead><tr>" + "".join(
                f'<th style="text-align:{aligns[idx] if idx < len(aligns) else "left"}">{_render_inline(h)}</th>'
                for idx, h in enumerate(headers)
            ) + "</tr></thead>"
            i += 2
            rows_html: list[str] = []
            while i < n and "|" in lines[i] and lines[i].strip():
                cells = _split_table_row(lines[i])
                row_tds = "".join(
                    f'<td style="text-align:{aligns[idx] if idx < len(aligns) else "left"}">{_render_inline(c)}</td>'
                    for idx, c in enumerate(cells)
                )
                rows_html.append(f"<tr>{row_tds}</tr>")
                i += 1
            tbody = "<tbody>" + "".join(rows_html) + "</tbody>"
            out.append(f'<div class="table-wrap"><table>{thead}{tbody}</table></div>')
            continue

        # 引用區塊
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            inner_html = render_yt_markdown("\n".join(quote_lines), allow_transcript_fold=False)
            out.append(f"<blockquote>{inner_html}</blockquote>")
            continue

        # 無序清單（支援子層縮排樣式）
        if re.match(r"^\s*[-*+]\s+", line):
            items: list[str] = []
            while i < n and re.match(r"^\s*[-*+]\s+", lines[i]):
                if allow_transcript_fold and TRANSCRIPT_HEAD_RE.match(lines[i]):
                    break
                indent = len(lines[i]) - len(lines[i].lstrip(" "))
                lvl = min(2, indent // 2)
                item_text = re.sub(r"^\s*[-*+]\s+", "", lines[i])
                cls = f' class="indent-{lvl}"' if lvl > 0 else ""
                items.append(f"<li{cls}>{_render_inline(item_text)}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue

        # 有序清單（支援子層縮排樣式）
        if re.match(r"^\s*\d+[.)]\s+", line):
            items = []
            while i < n and re.match(r"^\s*\d+[.)]\s+", lines[i]):
                indent = len(lines[i]) - len(lines[i].lstrip(" "))
                lvl = min(2, indent // 2)
                item_text = re.sub(r"^\s*\d+[.)]\s+", "", lines[i])
                cls = f' class="indent-{lvl}"' if lvl > 0 else ""
                items.append(f"<li{cls}>{_render_inline(item_text)}</li>")
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue

        # 一般段落
        para_lines: list[str] = [stripped]
        i += 1
        while i < n:
            nxt = lines[i]
            ns = nxt.strip()
            if (
                not ns
                or ns.startswith(("#", ">", "```"))
                or HR_RE.fullmatch(ns)
                or re.match(r"^\s*[-*+]\s+", nxt)
                or re.match(r"^\s*\d+[.)]\s+", nxt)
                or (allow_transcript_fold and TRANSCRIPT_HEAD_RE.match(nxt))
                or ("|" in nxt and i + 1 < n and _is_table_sep(lines[i + 1]))
            ):
                break
            para_lines.append(ns)
            i += 1
        out.append("<p>" + "<br>".join(_render_inline(pl) for pl in para_lines) + "</p>")

    return "\n".join(out)


def parse_day_markdown(date_str: str, raw_md: str) -> tuple[str, list[dict[str, Any]], str]:
    """解析單日 YYYY-MM-DD.md，回傳 (intro_html, episodes_meta, episodes_html)。"""
    cleaned = clean_gdocs_md(raw_md)
    matches = list(EP_SPLIT_RE.finditer(cleaned))
    if not matches:
        fallback_html = f'<article class="episode-card" id="ep-1">{render_yt_markdown(cleaned)}</article>'
        fallback_meta = [
            {
                "anchor": "ep-1",
                "title": f"{date_str} 頻道摘要",
                "channel": "未標示頻道",
                "speakers": "",
                "duration": "",
                "publishDate": date_str,
                "videoUrl": "",
                "watchIcon": "",
                "watchShort": "",
                "watchLabel": "",
                "oneLiner": "",
            }
        ]
        return "", fallback_meta, fallback_html

    intro_raw = cleaned[: matches[0].start()].strip()
    intro_html = render_yt_markdown(intro_raw, allow_transcript_fold=False) if intro_raw else ""

    episodes: list[dict[str, Any]] = []
    ep_blocks: list[str] = []
    for idx, m in enumerate(matches, 1):
        ep_title_raw = m.group(1).strip()
        start = m.end()
        end = matches[idx].start() if idx < len(matches) else len(cleaned)
        ep_body_raw = cleaned[start:end].strip()
        # 去除集與集之間最末尾多餘的分隔線，避免卡片底部雙線
        ep_body_clean = re.sub(r"\n+---+\s*$", "", ep_body_raw).strip()
        anchor = f"ep-{idx}"
        meta = _extract_episode_meta(ep_title_raw, ep_body_clean, anchor)
        episodes.append(meta)

        yt_chip = ""
        if meta["videoUrl"]:
            safe_url = html.escape(meta["videoUrl"], quote=True)
            yt_chip = f'<a class="ep-yt-link" href="{safe_url}" target="_blank" rel="noopener noreferrer">↗ 原片連結</a>'
        badge_html = ""
        if meta["watchLabel"]:
            badge_html = f'<span class="ep-pill watch">{html.escape(meta["watchLabel"])}</span>'
        dur_html = f'<span class="ep-pill">{html.escape(meta["duration"])}</span>' if meta["duration"] else ""
        ch_html = f'<span class="ep-pill ch">{html.escape(meta["channel"])}</span>'

        ep_inner = render_yt_markdown(ep_body_clean, allow_transcript_fold=True)
        ep_blocks.append(
            f'<section class="episode-card" id="{anchor}">'
            f'<div class="ep-meta-bar">{ch_html}{dur_html}{badge_html}{yt_chip}</div>'
            f'<h1 class="ep-heading">🎬 {_render_inline(ep_title_raw)}</h1>'
            f'<div class="ep-content">{ep_inner}</div>'
            f"</section>"
        )

    return intro_html, episodes, "\n".join(ep_blocks)


COMMON_WARM_CSS = """
    :root {
      color-scheme: light dark;
      --bg: #F7F3EB;
      --surface: #FFFDF9;
      --surface-2: #EFE9DD;
      --text: #29231E;
      --text-2: #4A4037;
      --muted: #7A6E63;
      --border: #E3D9C8;
      --accent: #9A4D2A;
      --accent-soft: #F4E6DC;
      --quote-bg: #F4EFE5;
      --topbar-bg: rgba(247, 243, 235, 0.92);
      --shadow: 0 2px 12px rgba(41, 35, 30, 0.06);
      --radius: 16px;
      --reader-size: 16.5px;
    }
    @media (prefers-color-scheme: dark) {
      :root:not([data-theme="light"]) {
        --bg: #181512;
        --surface: #221E1A;
        --surface-2: #2D2722;
        --text: #ECE4D8;
        --text-2: #CFC4B4;
        --muted: #9E9182;
        --border: #3A322B;
        --accent: #E08B5E;
        --accent-soft: #35261D;
        --quote-bg: #26211D;
        --topbar-bg: rgba(24, 21, 18, 0.92);
        --shadow: 0 3px 16px rgba(0, 0, 0, 0.35);
      }
    }
    :root[data-theme="dark"] {
      color-scheme: dark;
      --bg: #181512;
      --surface: #221E1A;
      --surface-2: #2D2722;
      --text: #ECE4D8;
      --text-2: #CFC4B4;
      --muted: #9E9182;
      --border: #3A322B;
      --accent: #E08B5E;
      --accent-soft: #35261D;
      --quote-bg: #26211D;
      --topbar-bg: rgba(24, 21, 18, 0.92);
      --shadow: 0 3px 16px rgba(0, 0, 0, 0.35);
    }
    :root[data-theme="light"] {
      color-scheme: light;
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    html, body {
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--text);
    }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "PingFang TC", "Noto Sans TC", "Hiragino Sans", "Microsoft JhengHei", sans-serif;
      line-height: 1.72;
      padding-bottom: calc(48px + env(safe-area-inset-bottom));
      -webkit-font-smoothing: antialiased;
    }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    .topbar {
      position: sticky;
      top: 0;
      z-index: 40;
      background: var(--topbar-bg);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border-bottom: 1px solid var(--border);
      padding-top: env(safe-area-inset-top);
    }
    .topbar-inner {
      max-width: 820px;
      margin: 0 auto;
      padding: 10px 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .nav-btn, .tool-btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      border-radius: 999px;
      padding: 6px 11px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      text-decoration: none;
      transition: background 0.15s ease, border-color 0.15s ease;
    }
    .nav-btn:hover, .tool-btn:hover {
      background: var(--surface-2);
      border-color: var(--accent);
      text-decoration: none;
    }
    .tool-group {
      display: flex;
      align-items: center;
      gap: 5px;
      flex-shrink: 0;
    }
    @media (max-width: 440px) {
      .nav-btn, .tool-btn { padding: 5px 8px; font-size: 11.5px; }
      .topbar-inner { padding: 9px 10px; gap: 6px; }
    }
    .wrap {
      max-width: 820px;
      margin: 0 auto;
      padding: 16px 14px 12px;
    }
    footer {
      max-width: 820px;
      margin: 26px auto 0;
      padding: 14px 14px 0;
      border-top: 1px solid var(--border);
      text-align: center;
      font-size: 12px;
      color: var(--muted);
    }
    .hidden { display: none !important; }
"""


THEME_INIT_JS = """
(function(){
  try {
    var t = localStorage.getItem('yt_reader_theme') || 'auto';
    if (t === 'light' || t === 'dark') document.documentElement.setAttribute('data-theme', t);
    var fs = parseFloat(localStorage.getItem('yt_reader_font') || '16.5');
    if (fs >= 14 && fs <= 22) document.documentElement.style.setProperty('--reader-size', fs + 'px');
  } catch (e) {}
})();
"""


def build_day_nav_html(prev_date: str | None, next_date: str | None) -> str:
    prev_html = (
        f'<a class="day-nav-card" href="./{prev_date}.html">'
        f'<span class="dn-dir">← 上一天</span>'
        f'<span class="dn-date">{prev_date} {weekday_label(prev_date)}</span>'
        f"</a>"
        if prev_date
        else '<span class="day-nav-card disabled"><span class="dn-dir">← 上一天</span><span class="dn-date">已是最早收錄</span></span>'
    )
    next_html = (
        f'<a class="day-nav-card right" href="./{next_date}.html">'
        f'<span class="dn-dir">下一天 →</span>'
        f'<span class="dn-date">{next_date} {weekday_label(next_date)}</span>'
        f"</a>"
        if next_date
        else '<span class="day-nav-card right disabled"><span class="dn-dir">下一天 →</span><span class="dn-date">已是最新收錄</span></span>'
    )
    return f'<!-- DAY_NAV_START --><nav class="day-nav" aria-label="相鄰日期導覽">{prev_html}{next_html}</nav><!-- DAY_NAV_END -->'


def render_day_page(
    date_str: str,
    intro_html: str,
    episodes: list[dict[str, Any]],
    episodes_html: str,
    prev_date: str | None,
    next_date: str | None,
) -> str:
    wd = weekday_label(date_str)
    ep_count = len(episodes)
    channels = list(dict.fromkeys(ep["channel"] for ep in episodes if ep.get("channel")))
    ch_line = "、".join(channels) if channels else "YouTube 頻道"

    toc_items = []
    for idx, ep in enumerate(episodes, 1):
        meta_bits = [html.escape(ep["channel"])]
        if ep["duration"]:
            meta_bits.append(html.escape(ep["duration"]))
        if ep["watchLabel"]:
            meta_bits.append(html.escape(ep["watchLabel"]))
        toc_items.append(
            f'<a class="toc-item" href="#{ep["anchor"]}">'
            f'<span class="toc-num">{idx:02d}</span>'
            f'<span class="toc-main">'
            f'<span class="toc-title">{html.escape(ep["title"])}</span>'
            f'<span class="toc-meta">{" · ".join(meta_bits)}</span>'
            f"</span>"
            f"</a>"
        )
    toc_block = (
        '<div class="toc-card">'
        f'<div class="toc-label">本日集數快跳（共 {ep_count} 集）</div>'
        f'<div class="toc-list">{"".join(toc_items)}</div>'
        "</div>"
        if ep_count >= 1
        else ""
    )

    intro_block = f'<section class="overview-card">{intro_html}</section>' if intro_html else ""
    day_nav_html = build_day_nav_html(prev_date, next_date)

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="robots" content="noindex, nofollow">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-title" content="YT 摘要 {date_str}">
  <title>{date_str} {wd}｜YT-Summary 每日摘要</title>
  <script>{THEME_INIT_JS.strip()}</script>
  <style>
{COMMON_WARM_CSS}
    .hero {{
      margin: 4px 0 14px;
      padding: 18px 18px 16px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
    }}
    .hero-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 8px;
    }}
    .hero-badge {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 12px;
      font-weight: 700;
      padding: 3px 10px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
    }}
    .hero-cockpit {{
      font-size: 12px;
      color: var(--muted);
      font-weight: 600;
    }}
    .hero h1 {{
      margin: 0 0 4px;
      font-size: 24px;
      line-height: 1.25;
      letter-spacing: -0.01em;
    }}
    .hero-sub {{
      font-size: 13.5px;
      color: var(--muted);
    }}
    .toc-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 12px 14px;
      margin-bottom: 14px;
      box-shadow: var(--shadow);
    }}
    .toc-label {{
      font-size: 12px;
      font-weight: 700;
      color: var(--muted);
      margin-bottom: 8px;
      letter-spacing: 0.02em;
    }}
    .toc-list {{ display: flex; flex-direction: column; gap: 6px; }}
    .toc-item {{
      display: flex;
      align-items: flex-start;
      gap: 10px;
      padding: 9px 10px;
      border-radius: 10px;
      background: var(--bg);
      border: 1px solid var(--border);
      color: var(--text);
      text-decoration: none;
    }}
    .toc-item:hover {{ border-color: var(--accent); text-decoration: none; }}
    .toc-num {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
      font-weight: 800;
      color: var(--accent);
      padding-top: 2px;
      flex-shrink: 0;
    }}
    .toc-main {{ display: flex; flex-direction: column; gap: 2px; min-width: 0; }}
    .toc-title {{ font-size: 14px; font-weight: 700; line-height: 1.38; color: var(--text); }}
    .toc-meta {{ font-size: 12px; color: var(--muted); }}
    .overview-card {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px 16px;
      margin-bottom: 16px;
      font-size: 14px;
      color: var(--text-2);
    }}
    .overview-card h1 {{ font-size: 17px; margin: 0 0 8px; color: var(--text); }}
    .overview-card ul {{ margin: 0; padding-left: 20px; }}
    .overview-card li {{ margin-bottom: 4px; }}
    .episode-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 20px 18px;
      margin-bottom: 18px;
      box-shadow: var(--shadow);
      scroll-margin-top: 66px;
      font-size: var(--reader-size);
    }}
    @media (max-width: 520px) {{
      .episode-card {{ padding: 16px 14px; }}
    }}
    .ep-meta-bar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      margin-bottom: 10px;
    }}
    .ep-pill {{
      font-size: 12px;
      font-weight: 700;
      padding: 2.5px 9px;
      border-radius: 999px;
      background: var(--surface-2);
      color: var(--text-2);
    }}
    .ep-pill.ch {{ background: var(--accent-soft); color: var(--accent); }}
    .ep-pill.watch {{ border: 1px solid var(--border); }}
    .ep-yt-link {{
      margin-left: auto;
      font-size: 12px;
      font-weight: 700;
      padding: 2.5px 9px;
      border-radius: 999px;
      border: 1px solid var(--accent);
      color: var(--accent);
      text-decoration: none;
    }}
    .ep-yt-link:hover {{ background: var(--accent-soft); text-decoration: none; }}
    .ep-heading {{
      font-size: 1.32em;
      line-height: 1.35;
      margin: 0 0 12px;
      color: var(--text);
      font-family: Georgia, "Songti TC", "Noto Serif TC", "PMingLiU", -apple-system, serif;
    }}
    .ep-content h2 {{
      font-size: 1.12em;
      margin: 1.35em 0 0.55em;
      padding-bottom: 5px;
      border-bottom: 1px solid var(--border);
      color: var(--text);
    }}
    .ep-content h3 {{
      font-size: 1.02em;
      margin: 1.15em 0 0.45em;
      color: var(--text);
    }}
    .ep-content h4 {{
      font-size: 0.96em;
      margin: 0.95em 0 0.35em;
      color: var(--text-2);
    }}
    .ep-content p {{
      margin: 0 0 0.85em;
      color: var(--text-2);
      overflow-wrap: break-word;
    }}
    .ep-content ul, .ep-content ol {{
      margin: 0 0 0.9em;
      padding-left: 22px;
      color: var(--text-2);
    }}
    .ep-content li {{ margin-bottom: 0.4em; overflow-wrap: break-word; }}
    .ep-content li.indent-1 {{ margin-left: 18px; list-style-type: circle; }}
    .ep-content li.indent-2 {{ margin-left: 34px; list-style-type: square; }}
    .ep-content hr {{
      border: none;
      border-top: 1px dashed var(--border);
      margin: 1.25em 0;
    }}
    .ep-content blockquote {{
      margin: 0.55em 0 0.95em;
      padding: 12px 14px;
      background: var(--quote-bg);
      border-left: 3px solid var(--accent);
      border-radius: 8px;
      color: var(--text-2);
    }}
    .ep-content blockquote p:last-child {{ margin-bottom: 0; }}
    .ep-content code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.86em;
      padding: 1.5px 5px;
      border-radius: 5px;
      background: var(--surface-2);
    }}
    .ep-content pre {{
      overflow-x: auto;
      padding: 12px;
      border-radius: 10px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      font-size: 0.85em;
      line-height: 1.55;
    }}
    .table-wrap {{
      overflow-x: auto;
      margin: 0 0 1em;
      border: 1px solid var(--border);
      border-radius: 10px;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.9em; min-width: 380px; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }}
    th {{ background: var(--surface-2); font-weight: 700; }}
    tr:last-child td {{ border-bottom: none; }}
    .transcript-box {{
      margin: 0.55em 0 1.1em;
      border: 1px solid var(--border);
      border-radius: 12px;
      background: var(--bg);
      overflow: hidden;
    }}
    .transcript-summary {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 9px 13px;
      cursor: pointer;
      list-style: none;
      background: var(--surface-2);
      font-size: 13px;
      font-weight: 700;
      color: var(--text);
      user-select: none;
    }}
    .transcript-summary::-webkit-details-marker {{ display: none; }}
    .ts-hint {{ font-size: 11.5px; color: var(--muted); font-weight: 500; }}
    .transcript-body {{
      padding: 12px 14px;
      color: var(--text-2);
      overflow-wrap: break-word;
    }}
    .transcript-body blockquote {{
      margin: 0;
      padding: 10px 12px;
      border-left: 3px solid var(--accent);
      background: var(--quote-bg);
      border-radius: 8px;
    }}
    .transcript-body > *:last-child {{ margin-bottom: 0; }}
    .day-nav {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
      margin-top: 10px;
    }}
    .day-nav-card {{
      display: flex;
      flex-direction: column;
      gap: 2px;
      padding: 12px 14px;
      border-radius: 12px;
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--text);
      text-decoration: none;
      box-shadow: var(--shadow);
    }}
    .day-nav-card:hover {{ border-color: var(--accent); text-decoration: none; }}
    .day-nav-card.right {{ text-align: right; }}
    .day-nav-card.disabled {{ opacity: 0.5; pointer-events: none; }}
    .dn-dir {{ font-size: 11.5px; font-weight: 700; color: var(--accent); }}
    .dn-date {{ font-size: 13.5px; font-weight: 700; color: var(--text); }}
    .top-fab {{
      position: fixed;
      right: 16px;
      bottom: calc(20px + env(safe-area-inset-bottom));
      width: 40px;
      height: 40px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--accent);
      font-size: 17px;
      font-weight: 800;
      cursor: pointer;
      box-shadow: var(--shadow);
      opacity: 0;
      pointer-events: none;
      transition: opacity 0.2s ease;
      z-index: 35;
    }}
    .top-fab.show {{ opacity: 1; pointer-events: auto; }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="nav-btn" href="./">← 列表</a>
      <div class="tool-group">
        <button type="button" class="tool-btn" id="font-dec" aria-label="縮小字級">A-</button>
        <button type="button" class="tool-btn" id="font-inc" aria-label="放大字級">A+</button>
        <button type="button" class="tool-btn" id="ts-toggle-all">收合逐字稿</button>
        <button type="button" class="tool-btn" id="theme-toggle" aria-label="切換深淺色">🌓</button>
      </div>
    </div>
  </header>

  <main class="wrap">
    <section class="hero">
      <div class="hero-top">
        <span class="hero-badge">📺 {ep_count} 集頻道摘要</span>
        <a class="hero-cockpit" href="../">← 投資決策座艙</a>
      </div>
      <h1>{date_str}（{wd}）</h1>
      <div class="hero-sub">涵蓋頻道：{html.escape(ch_line)}</div>
    </section>

    {toc_block}
    {intro_block}
    {episodes_html}
    {day_nav_html}
  </main>

  <button type="button" class="top-fab" id="top-fab" aria-label="回到頂端">↑</button>
  <footer>本頁已設為 noindex, nofollow，僅供個人閱讀參考。</footer>

  <script>
  (function() {{
    var themeBtn = document.getElementById('theme-toggle');
    var themeOrder = ['auto', 'light', 'dark'];
    var themeIcons = {{ auto: '🌓', light: '☀️', dark: '🌙' }};
    function getTheme() {{
      try {{ return localStorage.getItem('yt_reader_theme') || 'auto'; }} catch (e) {{ return 'auto'; }}
    }}
    function applyTheme(mode) {{
      if (mode === 'auto') document.documentElement.removeAttribute('data-theme');
      else document.documentElement.setAttribute('data-theme', mode);
      themeBtn.textContent = themeIcons[mode] || '🌓';
      themeBtn.title = '主題：' + (mode === 'auto' ? '自動' : (mode === 'light' ? '暖紙淺色' : '暖炭深色'));
      try {{ localStorage.setItem('yt_reader_theme', mode); }} catch (e) {{}}
    }}
    applyTheme(getTheme());
    themeBtn.addEventListener('click', function() {{
      var cur = getTheme();
      var next = themeOrder[(themeOrder.indexOf(cur) + 1) % themeOrder.length];
      applyTheme(next);
    }});

    var sizes = [15, 16.5, 18, 20];
    function getSize() {{
      try {{
        var v = parseFloat(localStorage.getItem('yt_reader_font') || '16.5');
        return isNaN(v) ? 16.5 : v;
      }} catch (e) {{ return 16.5; }}
    }}
    function nearestIdx(v) {{
      var best = 0;
      for (var i = 1; i < sizes.length; i++) {{
        if (Math.abs(sizes[i] - v) < Math.abs(sizes[best] - v)) best = i;
      }}
      return best;
    }}
    function setSize(v) {{
      document.documentElement.style.setProperty('--reader-size', v + 'px');
      try {{ localStorage.setItem('yt_reader_font', String(v)); }} catch (e) {{}}
    }}
    document.getElementById('font-dec').addEventListener('click', function() {{
      var idx = nearestIdx(getSize());
      setSize(sizes[Math.max(0, idx - 1)]);
    }});
    document.getElementById('font-inc').addEventListener('click', function() {{
      var idx = nearestIdx(getSize());
      setSize(sizes[Math.min(sizes.length - 1, idx + 1)]);
    }});

    var tsBtn = document.getElementById('ts-toggle-all');
    var boxes = Array.prototype.slice.call(document.querySelectorAll('details.transcript-box'));
    function syncTsLabel() {{
      if (!boxes.length) {{ tsBtn.classList.add('hidden'); return; }}
      var anyOpen = boxes.some(function(b) {{ return b.open; }});
      tsBtn.textContent = anyOpen ? '收合逐字稿' : '展開逐字稿';
    }}
    syncTsLabel();
    boxes.forEach(function(b) {{ b.addEventListener('toggle', syncTsLabel); }});
    tsBtn.addEventListener('click', function() {{
      var anyOpen = boxes.some(function(b) {{ return b.open; }});
      boxes.forEach(function(b) {{ b.open = !anyOpen; }});
      syncTsLabel();
    }});

    var fab = document.getElementById('top-fab');
    window.addEventListener('scroll', function() {{
      fab.classList.toggle('show', window.scrollY > 420);
    }}, {{ passive: true }});
    fab.addEventListener('click', function() {{
      window.scrollTo({{ top: 0, behavior: 'smooth' }});
    }});
  }})();
  </script>
</body>
</html>
"""


def render_index_page(days_desc: list[dict[str, Any]], generated_at: str) -> str:
    total_days = len(days_desc)
    total_eps = sum(d["episodeCount"] for d in days_desc)
    ch_counter: Counter[str] = Counter()
    for d in days_desc:
        for ep in d["episodes"]:
            if ep.get("channel"):
                ch_counter[ep["channel"]] += 1
    unique_channels = len(ch_counter)
    latest_date = days_desc[0]["date"] if days_desc else "—"
    payload = {
        "generatedAt": generated_at,
        "days": days_desc,
    }
    json_str = safe_json_for_script(payload)

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="robots" content="noindex, nofollow">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-title" content="YT 頻道摘要">
  <title>YT-Summary｜每日頻道摘要閱讀器</title>
  <script>{THEME_INIT_JS.strip()}</script>
  <style>
{COMMON_WARM_CSS}
    .brand-mark {{
      display: inline-flex;
      align-items: center;
      gap: 7px;
      font-size: 16px;
      font-weight: 800;
      letter-spacing: -0.01em;
      color: var(--text);
    }}
    .hero {{
      margin: 6px 0 14px;
      padding: 18px 18px 15px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
    }}
    .hero h1 {{
      margin: 0 0 4px;
      font-size: 22px;
      line-height: 1.28;
      font-family: Georgia, "Songti TC", "Noto Serif TC", -apple-system, serif;
    }}
    .hero p {{
      margin: 0;
      font-size: 13.5px;
      color: var(--muted);
    }}
    .stats-grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 8px;
      margin-bottom: 14px;
    }}
    @media (max-width: 560px) {{
      .stats-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    }}
    .stat-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 10px 12px;
      box-shadow: var(--shadow);
    }}
    .stat-label {{ font-size: 11.5px; color: var(--muted); font-weight: 600; }}
    .stat-val {{
      font-size: 20px;
      font-weight: 800;
      margin-top: 2px;
      font-variant-numeric: tabular-nums;
      color: var(--text);
    }}
    .stat-val.date {{ font-size: 16.5px; padding-top: 3px; color: var(--accent); }}
    .search-box {{
      margin-bottom: 10px;
    }}
    .search-input {{
      width: 100%;
      padding: 11px 14px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      font-size: 14.5px;
      outline: none;
      box-shadow: var(--shadow);
    }}
    .search-input:focus {{ border-color: var(--accent); }}
    .chips {{
      display: flex;
      gap: 6px;
      overflow-x: auto;
      padding: 2px 0 12px;
      scrollbar-width: none;
    }}
    .chips::-webkit-scrollbar {{ display: none; }}
    .chip {{
      flex-shrink: 0;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text-2);
      border-radius: 999px;
      padding: 5.5px 11px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
    }}
    .chip.active {{
      background: var(--accent);
      color: #fff;
      border-color: var(--accent);
    }}
    .day-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px 15px;
      margin-bottom: 12px;
      box-shadow: var(--shadow);
    }}
    .day-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding-bottom: 10px;
      margin-bottom: 10px;
      border-bottom: 1px solid var(--border);
      text-decoration: none;
      color: var(--text);
    }}
    .day-head:hover {{ text-decoration: none; }}
    .day-head:hover .day-open {{ text-decoration: underline; }}
    .day-title-wrap {{ display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }}
    .day-date {{ font-size: 17px; font-weight: 800; font-variant-numeric: tabular-nums; }}
    .day-wd {{ font-size: 12.5px; color: var(--muted); font-weight: 600; }}
    .day-badge {{
      font-size: 11.5px;
      font-weight: 700;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--surface-2);
      color: var(--text-2);
    }}
    .day-open {{ font-size: 12.5px; font-weight: 700; color: var(--accent); white-space: nowrap; }}
    .ep-list {{ display: flex; flex-direction: column; gap: 8px; }}
    .ep-row {{
      display: block;
      padding: 10px 11px;
      border-radius: 11px;
      background: var(--bg);
      border: 1px solid var(--border);
      color: var(--text);
      text-decoration: none;
      transition: border-color 0.15s ease;
    }}
    .ep-row:hover {{ border-color: var(--accent); text-decoration: none; }}
    .ep-row-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
      margin-bottom: 4px;
    }}
    .ch-tag {{
      font-size: 11.5px;
      font-weight: 700;
      padding: 1.5px 8px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
    }}
    .meta-mini {{ font-size: 11.5px; color: var(--muted); font-weight: 600; }}
    .ep-row-title {{
      font-size: 14.5px;
      font-weight: 700;
      line-height: 1.4;
      color: var(--text);
    }}
    .empty-state {{
      text-align: center;
      padding: 36px 16px;
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: var(--radius);
      color: var(--muted);
      font-size: 14px;
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="nav-btn" href="../">← 投資座艙</a>
      <span class="brand-mark">📺 YT 摘要</span>
      <button type="button" class="tool-btn" id="theme-toggle" aria-label="切換深淺色">🌓 自動</button>
    </div>
  </header>

  <main class="wrap">
    <section class="hero">
      <h1>YouTube 追蹤頻道每日摘要</h1>
      <p>暖紙感手機閱讀器｜更新快照：{generated_at}（每日 09:15 自動增量同步）</p>
    </section>

    <section class="stats-grid" aria-label="收錄統計">
      <div class="stat-card">
        <div class="stat-label">收錄天數</div>
        <div class="stat-val">{total_days}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">總節目集數</div>
        <div class="stat-val">{total_eps}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">涵蓋頻道數</div>
        <div class="stat-val">{unique_channels}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">最新日期</div>
        <div class="stat-val date">{latest_date}</div>
      </div>
    </section>

    <div class="search-box">
      <input type="search" class="search-input" id="search-input" placeholder="搜尋日期、頻道、節目名稱、講者或一句話核心…">
    </div>
    <div class="chips" id="channel-chips" role="group" aria-label="頻道篩選"></div>

    <section id="day-list"></section>
    <div class="empty-state hidden" id="empty-state">找不到符合篩選條件的節目或日期，請試試其他關鍵字。</div>
  </main>

  <footer>本頁已設為 noindex, nofollow，僅供個人閱讀參考。</footer>

  <script id="yt-index-data" type="application/json">{json_str}</script>
  <script>
  (function() {{
    var themeBtn = document.getElementById('theme-toggle');
    var themeOrder = ['auto', 'light', 'dark'];
    var themeLabels = {{ auto: '🌓 自動', light: '☀️ 暖紙', dark: '🌙 暗炭' }};
    function getTheme() {{
      try {{ return localStorage.getItem('yt_reader_theme') || 'auto'; }} catch (e) {{ return 'auto'; }}
    }}
    function applyTheme(mode) {{
      if (mode === 'auto') document.documentElement.removeAttribute('data-theme');
      else document.documentElement.setAttribute('data-theme', mode);
      themeBtn.textContent = themeLabels[mode] || '🌓 自動';
      try {{ localStorage.setItem('yt_reader_theme', mode); }} catch (e) {{}}
    }}
    applyTheme(getTheme());
    themeBtn.addEventListener('click', function() {{
      var cur = getTheme();
      applyTheme(themeOrder[(themeOrder.indexOf(cur) + 1) % themeOrder.length]);
    }});

    var dataEl = document.getElementById('yt-index-data');
    var data = JSON.parse(dataEl.textContent);
    var days = data.days || [];
    var weekdays = ['日', '一', '二', '三', '四', '五', '六'];

    function esc(s) {{
      return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }}
    function getWd(dateStr) {{
      var parts = dateStr.split('-');
      if (parts.length !== 3) return '';
      var dt = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
      return '週' + weekdays[dt.getDay()];
    }}

    var chCount = {{}};
    days.forEach(function(d) {{
      (d.episodes || []).forEach(function(ep) {{
        var ch = ep.channel || '未標示頻道';
        chCount[ch] = (chCount[ch] || 0) + 1;
      }});
    }});
    var channels = Object.keys(chCount).sort(function(a, b) {{
      return chCount[b] - chCount[a] || a.localeCompare(b, 'zh-Hant');
    }});

    var activeChannel = 'ALL';
    var query = '';
    var chipsEl = document.getElementById('channel-chips');
    var listEl = document.getElementById('day-list');
    var emptyEl = document.getElementById('empty-state');

    function renderChips() {{
      var html = '<button type="button" class="chip' + (activeChannel === 'ALL' ? ' active' : '') + '" data-ch="ALL">全部頻道</button>';
      channels.forEach(function(ch) {{
        var active = activeChannel === ch ? ' active' : '';
        html += '<button type="button" class="chip' + active + '" data-ch="' + esc(ch) + '">' + esc(ch) + ' (' + chCount[ch] + ')</button>';
      }});
      chipsEl.innerHTML = html;
      Array.prototype.slice.call(chipsEl.querySelectorAll('.chip')).forEach(function(btn) {{
        btn.addEventListener('click', function() {{
          activeChannel = btn.getAttribute('data-ch') || 'ALL';
          renderChips();
          renderList();
        }});
      }});
    }}

    function renderList() {{
      var q = query.trim().toLowerCase();
      var html = '';
      var shownDays = 0;

      days.forEach(function(d) {{
        var matchedEps = (d.episodes || []).filter(function(ep) {{
          if (activeChannel !== 'ALL' && (ep.channel || '未標示頻道') !== activeChannel) return false;
          if (!q) return true;
          var hay = [d.date, ep.channel, ep.title, ep.speakers, ep.oneLiner, ep.watchLabel].join(' ').toLowerCase();
          return hay.indexOf(q) !== -1;
        }});
        if (!matchedEps.length) return;
        shownDays += 1;

        var epHtml = matchedEps.map(function(ep) {{
          var extras = '';
          if (ep.duration) extras += '<span class="meta-mini">⏱ ' + esc(ep.duration) + '</span>';
          if (ep.watchLabel) extras += '<span class="meta-mini">' + esc(ep.watchLabel) + '</span>';
          return '<a class="ep-row" href="./' + esc(d.date) + '.html#' + esc(ep.anchor) + '">' +
            '<div class="ep-row-top">' +
              '<span class="ch-tag">' + esc(ep.channel) + '</span>' +
              extras +
            '</div>' +
            '<div class="ep-row-title">' + esc(ep.title) + '</div>' +
          '</a>';
        }}).join('');

        html += '<article class="day-card">' +
          '<a class="day-head" href="./' + esc(d.date) + '.html">' +
            '<div class="day-title-wrap">' +
              '<span class="day-date">' + esc(d.date) + '</span>' +
              '<span class="day-wd">' + esc(getWd(d.date)) + '</span>' +
              '<span class="day-badge">' + d.episodeCount + ' 集</span>' +
            '</div>' +
            '<span class="day-open">閱讀全文 →</span>' +
          '</a>' +
          '<div class="ep-list">' + epHtml + '</div>' +
        '</article>';
      }});

      listEl.innerHTML = html;
      emptyEl.classList.toggle('hidden', shownDays > 0);
    }}

    document.getElementById('search-input').addEventListener('input', function(e) {{
      query = e.target.value || '';
      renderList();
    }});

    renderChips();
    renderList();
  }})();
  </script>
</body>
</html>
"""


def _load_existing_index(index_path: Path) -> list[dict[str, Any]]:
    if not index_path.exists():
        return []
    text = index_path.read_text(encoding="utf-8")
    m = re.search(r'<script\s+id=["\']yt-index-data["\']\s+type=["\']application/json["\']\s*>(.*?)</script>', text, re.S)
    if not m:
        return []
    raw = m.group(1).replace("<\\/", "</")
    data = json.loads(raw)
    return list(data.get("days") or [])


def _update_day_nav_in_file(html_path: Path, prev_date: str | None, next_date: str | None) -> None:
    if not html_path.exists():
        return
    txt = html_path.read_text(encoding="utf-8")
    new_nav = build_day_nav_html(prev_date, next_date)
    if "<!-- DAY_NAV_START -->" in txt and "<!-- DAY_NAV_END -->" in txt:
        updated = re.sub(
            r"<!-- DAY_NAV_START -->.*?<!-- DAY_NAV_END -->",
            new_nav,
            txt,
            count=1,
            flags=re.S,
        )
        if updated != txt:
            html_path.write_text(updated, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="建置 YT-Summary 暖紙感手機閱讀器子站")
    parser.add_argument("--input-dir", required=True, help="包含 YYYY-MM-DD.md 的目錄")
    parser.add_argument("--meta-json", required=False, help="{date: {modifiedTime}} JSON 路徑")
    parser.add_argument("--out-dir", required=True, help="輸出目錄（例如 repo/yt-summary）")
    parser.add_argument("--incremental", action="store_true", help="增量模式：僅重產 input-dir 中出現的日期頁並更新相鄰導覽")
    args = parser.parse_args()

    in_dir = Path(args.input_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    meta_map: dict[str, dict[str, Any]] = {}
    if args.meta_json and Path(args.meta_json).exists():
        meta_map = json.loads(Path(args.meta_json).read_text(encoding="utf-8"))

    md_files: list[tuple[str, Path]] = []
    for p in sorted(in_dir.glob("*.md")):
        m = DATE_MD_RE.match(p.name)
        if m:
            md_files.append((m.group(1), p))

    days_by_date: dict[str, dict[str, Any]] = {}
    if args.incremental:
        for d in _load_existing_index(out_dir / "index.html"):
            if d.get("date"):
                days_by_date[d["date"]] = d

    parsed_days: dict[str, tuple[str, list[dict[str, Any]], str]] = {}
    for date_str, md_path in md_files:
        raw_md = md_path.read_text(encoding="utf-8")
        intro_html, episodes, episodes_html = parse_day_markdown(date_str, raw_md)
        parsed_days[date_str] = (intro_html, episodes, episodes_html)
        mod_time = ""
        if isinstance(meta_map.get(date_str), dict):
            mod_time = str(meta_map[date_str].get("modifiedTime") or "")
        elif isinstance(meta_map.get(date_str), str):
            mod_time = meta_map[date_str]
        days_by_date[date_str] = {
            "date": date_str,
            "modifiedTime": mod_time,
            "episodeCount": len(episodes),
            "episodes": episodes,
        }

    all_dates_asc = sorted(days_by_date.keys())
    for idx, date_str in enumerate(all_dates_asc):
        prev_d = all_dates_asc[idx - 1] if idx > 0 else None
        next_d = all_dates_asc[idx + 1] if idx + 1 < len(all_dates_asc) else None
        day_out = out_dir / f"{date_str}.html"
        if date_str in parsed_days:
            intro_html, episodes, episodes_html = parsed_days[date_str]
            day_html = render_day_page(date_str, intro_html, episodes, episodes_html, prev_d, next_d)
            day_out.write_text(day_html, encoding="utf-8")
        else:
            _update_day_nav_in_file(day_out, prev_d, next_d)

    days_desc = [days_by_date[d] for d in reversed(all_dates_asc)]
    generated_at = datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M")
    index_html = render_index_page(days_desc, generated_at)
    (out_dir / "index.html").write_text(index_html, encoding="utf-8")

    total_eps = sum(d["episodeCount"] for d in days_desc)
    print(
        f"建置完成：{out_dir}｜本次處理：{len(parsed_days)} 份｜"
        f"累計天數：{len(days_desc)} 天｜總集數：{total_eps} 集"
    )


if __name__ == "__main__":
    main()
