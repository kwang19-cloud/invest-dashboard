#!/usr/bin/env python3
"""YAML Frontmatter 解析與 XSS 安全的 Markdown 轉 HTML 工具（純標準函式庫）。"""

from __future__ import annotations

import html
import json
import re
from typing import Any


def _parse_scalar(raw: str) -> Any:
    """解析單一 YAML 純量值。"""
    val = raw.strip()
    if val == "":
        return ""
    if val.lower() == "true":
        return True
    if val.lower() == "false":
        return False
    if val.lower() in ("null", "none", "~"):
        return None
    # JSON 字串或陣列
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("[") and val.endswith("]")):
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            pass
    # 單引號字串
    if val.startswith("'") and val.endswith("'") and len(val) >= 2:
        return val[1:-1].replace("''", "'")
    # 未加引號之簡易陣列 [a, b]
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in inner.split(",")]
    # 數字
    if re.fullmatch(r"-?\d+", val):
        try:
            return int(val)
        except ValueError:
            return val
    return val


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """解析 Markdown 檔案的 YAML Frontmatter 與正文。"""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if normalized.startswith("\ufeff"):
        normalized = normalized[1:]
    if not normalized.startswith("---\n"):
        return {}, normalized.strip()

    end_match = re.search(r"\n---\s*(\n|$)", normalized[4:])
    if not end_match:
        return {}, normalized.strip()

    yaml_block = normalized[4 : 4 + end_match.start()]
    body = normalized[4 + end_match.end() :].strip()

    data: dict[str, Any] = {}
    current_list_key: str | None = None

    for line in yaml_block.split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        # YAML 條列項目
        if current_list_key and re.match(r"^\s*-\s+", line):
            item_raw = re.sub(r"^\s*-\s+", "", line, count=1)
            data.setdefault(current_list_key, []).append(_parse_scalar(item_raw))
            continue

        current_list_key = None
        if ":" not in line:
            continue
        key, raw_val = line.split(":", 1)
        key = key.strip()
        raw_val = raw_val.strip()
        if not key:
            continue
        if raw_val == "":
            data[key] = []
            current_list_key = key
        else:
            data[key] = _parse_scalar(raw_val)

    return data, body


def _safe_url(url: str) -> str:
    """僅允許安全的 URL 協定，避免 javascript: 等注入。"""
    cleaned = url.strip()
    if cleaned.startswith(("http://", "https://", "mailto:", "#", "/")):
        return html.escape(cleaned, quote=True)
    return "#"


def _render_inline(text: str) -> str:
    """轉換行內 Markdown（先跳脫 HTML，再套用行內語法）。"""
    # 暫存行內程式碼避免內部符號被二次轉換
    code_tokens: list[str] = []

    def _code_repl(match: re.Match[str]) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{html.escape(match.group(1))}</code>")
        return f"\x00CODE{idx}\x00"

    escaped = re.sub(r"`([^`]+)`", _code_repl, text)
    escaped = html.escape(escaped, quote=False)

    # 圖片降級為安全連結文字，避免外部追蹤請求
    escaped = re.sub(
        r"!\[([^\]]*)\]\(([^)]+)\)",
        lambda m: f'<a href="{_safe_url(html.unescape(m.group(2)))}" target="_blank" rel="noopener noreferrer">[{m.group(1) or "圖片"}]</a>',
        escaped,
    )
    # 連結 [label](url)
    escaped = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: f'<a href="{_safe_url(html.unescape(m.group(2)))}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>',
        escaped,
    )
    # 粗斜體 / 粗體 / 斜體
    escaped = re.sub(r"\*\*\*([^*]+)\*\*\*", r"<strong><em>\1</em></strong>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)
    # 刪除線
    escaped = re.sub(r"~~([^~]+)~~", r"<del>\1</del>", escaped)

    for idx, token in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", token)
    return escaped


def _is_table_sep(line: str) -> bool:
    s = line.strip()
    if "|" not in s:
        return False
    cells = [c.strip() for c in s.strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def _split_table_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def markdown_to_html(md_text: str) -> str:
    """將 Markdown 文字安全轉換為乾淨語意 HTML。"""
    # 移除 HTML 註解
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
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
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
            inner_html = markdown_to_html("\n".join(quote_lines))
            out.append(f"<blockquote>{inner_html}</blockquote>")
            continue

        # 無序清單
        if re.match(r"^\s*[-*+]\s+", line):
            items: list[str] = []
            while i < n and re.match(r"^\s*[-*+]\s+", lines[i]):
                item_text = re.sub(r"^\s*[-*+]\s+", "", lines[i])
                # 支援簡易核取方塊
                if re.match(r"^\[[ xX]\]\s+", item_text):
                    checked = item_text[1].lower() == "x"
                    label = item_text[4:]
                    mark = "☑" if checked else "☐"
                    items.append(f'<li class="task-item"><span class="task-mark">{mark}</span> {_render_inline(label)}</li>')
                else:
                    items.append(f"<li>{_render_inline(item_text)}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue

        # 有序清單
        if re.match(r"^\s*\d+[.)]\s+", line):
            items = []
            while i < n and re.match(r"^\s*\d+[.)]\s+", lines[i]):
                item_text = re.sub(r"^\s*\d+[.)]\s+", "", lines[i])
                items.append(f"<li>{_render_inline(item_text)}</li>")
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
                or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", ns)
                or re.match(r"^\s*[-*+]\s+", nxt)
                or re.match(r"^\s*\d+[.)]\s+", nxt)
                or ("|" in nxt and i + 1 < n and _is_table_sep(lines[i + 1]))
            ):
                break
            para_lines.append(ns)
            i += 1
        out.append("<p>" + "<br>".join(_render_inline(pl) for pl in para_lines) + "</p>")

    return "\n".join(out)


def safe_json_for_script(obj: Any) -> str:
    """序列化為可安全嵌入 <script type="application/json"> 的 JSON 字串。"""
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
