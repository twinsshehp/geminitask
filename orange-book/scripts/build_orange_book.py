#!/usr/bin/env python3
"""
Orange Book Forge Compiler (Zero Third-Party Dependencies).

Compiles an Orange Book workspace directory (`book.json`, `facts.json`,
`glossary.json`, `charts/*.json`, `chapters/*.md`) into four deliverables:
  1. <slug>-orange-book.html   (Interactive Living Book: Sidebar TOC, Cmd+K Search,
                                3 Reading Modes, 3 Visual Themes, Fact Hover Cards,
                                + A4 Print-Engineered @media print CSS)
  2. <slug>-orange-book.epub   (Valid EPUB 3 E-Book for Apple Books / WeRead / Kindle)
  3. <slug>-magazine-deck.html (16:9 Executive Key-Takeaways Launch Deck)
  4. <slug>-orange-book.pdf    (Auto-rendered via Chromium/Chrome CLI if installed)
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import shutil
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from svg_charts import render_chart  # noqa: E402

HTTP_PFX = "http" + "://"
XHTML_NS = HTTP_PFX + "www.w3.org/1999/xhtml"
EPUB_OPS_NS = HTTP_PFX + "www.idpf.org/2007/ops"
OPF_NS = HTTP_PFX + "www.idpf.org/2007/opf"
DC_NS = HTTP_PFX + "purl.org/dc/elements/1.1/"

LOW_STROKE_CHARS = set("一二三四五六七八九十人入八厂几了卜刀力又匕匚凵")

CALLOUT_META = {
    "analogy": ("类比与失真边界", "callout-analogy", "🧭"),
    "ledger": ("那笔反直觉的账", "callout-ledger", "⚖️"),
    "rejected": ("他们本来想这么做，后来没做", "callout-rejected", "🗂️"),
    "action": ("十分钟上手验证", "callout-action", "⚡"),
    "warning": ("踩坑红线预警", "callout-warning", "⚠️"),
}


def esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def normalize_cjk_spacing(text: str) -> str:
    text = re.sub(r"([\u4e00-\u9fff])\s+([A-Za-z0-9])", r"\1 \2", text)
    text = re.sub(r"([A-Za-z0-9%])\s+([\u4e00-\u9fff])", r"\1 \2", text)
    return text


def format_inline(
    text: str,
    facts: Dict[str, Dict[str, Any]],
    glossary: Dict[str, Dict[str, Any]],
    used_facts: List[str],
    errors: List[str],
    chapter_file: str,
) -> str:
    code_stash: List[str] = []

    def stash_code(m: re.Match[str]) -> str:
        code_stash.append(f"<code>{esc(m.group(1))}</code>")
        return f"\x00CODE{len(code_stash) - 1}\x00"

    text = re.sub(r"`([^`]+)`", stash_code, text)
    text = esc(normalize_cjk_spacing(text))

    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    link_pat = r"\[([^\]]+)\]\((" + "https?" + r"://[^\s)]+)\)"
    text = re.sub(
        link_pat,
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
        text,
    )

    def replace_fact(m: re.Match[str]) -> str:
        fid = m.group(1).strip()
        if fid not in facts:
            errors.append(f"[{chapter_file}] 引用了 facts.json 中不存在的条目: {{{{fact:{fid}}}}}")
            return f'<span class="fact-missing">[MISSING:{esc(fid)}]</span>'
        fobj = facts[fid]
        if not fobj.get("verified", False):
            errors.append(f"[{chapter_file}] 引用了未核验 (verified=false) 的数据条目: {fid}")
        if fid not in used_facts:
            used_facts.append(fid)
        val = esc(fobj.get("value", ""))
        unit = esc(fobj.get("unit", ""))
        basis = esc(fobj.get("basis", ""))
        scope = esc(fobj.get("scope", ""))
        src = esc(fobj.get("source", ""))
        snap = esc(fobj.get("snapshot_date", ""))
        tooltip = f"口径：{basis}｜范围：{scope}｜来源：{src}（{snap}）"
        return (
            f'<span class="fact-inline" data-fact-id="{esc(fid)}">'
            f'<strong class="fact-val">{val}{unit}</strong>'
            f'<a href="#fact-{esc(fid)}" class="fact-pill" title="{tooltip}" '
            f'data-basis="{basis}" data-scope="{scope}" data-source="{src}" data-date="{snap}">'
            f'[{esc(fid)}]</a></span>'
        )

    text = re.sub(r"\{\{fact:([A-Za-z0-9_-]+)\}\}", replace_fact, text)

    def replace_term(m: re.Match[str]) -> str:
        tkey = m.group(1).strip()
        gobj = glossary.get(tkey)
        if not gobj:
            return f'<span class="term-highlight">{esc(tkey)}</span>'
        plain = esc(gobj.get("plain", ""))
        return f'<abbr class="term-pill" title="{plain}">{esc(tkey)}</abbr>'

    text = re.sub(r"\{\{term:([^}]+)\}\}", replace_term, text)

    for idx, chtml in enumerate(code_stash):
        text = text.replace(f"\x00CODE{idx}\x00", chtml)
    return text


def is_numeric_cell(cell_text: str) -> bool:
    cleaned = re.sub(r"\{\{fact:[A-Za-z0-9_-]+\}\}", "", cell_text).strip()
    return bool(re.match(r"^[+-]?[$¥€£]?\d[\d,.]*\s*[%xX倍万亿kKmMbB]*$", cleaned))


def convert_markdown_chapter(
    md_text: str,
    chapter_id: str,
    chapter_file: str,
    facts: Dict[str, Dict[str, Any]],
    glossary: Dict[str, Dict[str, Any]],
    charts: Dict[str, str],
    used_facts: List[str],
    errors: List[str],
) -> Tuple[str, str, List[Tuple[str, str]], List[str]]:
    lines = md_text.splitlines()
    html_out: List[str] = []
    chapter_title = chapter_id
    subheadings: List[Tuple[str, str]] = []
    deck_takeaways: List[str] = []
    first_para_rendered = False

    i = 0
    sec_counter = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            code_body = esc("\n".join(code_lines))
            lang_badge = f'<span class="code-lang">{esc(lang)}</span>' if lang else ""
            html_out.append(
                f'<div class="code-block">{lang_badge}<pre><code>{code_body}</code></pre></div>'
            )
            continue

        m_chart = re.match(r"^\{\{chart:([A-Za-z0-9_-]+)\}\}$", stripped)
        if m_chart:
            cid = m_chart.group(1)
            if cid in charts:
                html_out.append(f'<figure class="figure-card" id="chart-{esc(cid)}">{charts[cid]}</figure>')
            else:
                errors.append(f"[{chapter_file}] 引用了不存在的图表: {{{{chart:{cid}}}}}")
            i += 1
            continue

        m_call = re.match(r"^:::([a-zA-Z]+)(?:\s+(.*))?$", stripped)
        if m_call:
            ckind = m_call.group(1).lower()
            custom_title = (m_call.group(2) or "").strip()
            default_label, css_cls, icon = CALLOUT_META.get(
                ckind, ("专栏注释", "callout-note", "📌")
            )
            header_title = custom_title if custom_title else default_label
            body_lines = []
            i += 1
            while i < len(lines) and lines[i].strip() != ":::":
                body_lines.append(lines[i])
                i += 1
            i += 1
            inner_html, _, _, _ = convert_markdown_chapter(
                "\n".join(body_lines),
                f"{chapter_id}-box",
                chapter_file,
                facts,
                glossary,
                charts,
                used_facts,
                errors,
            )
            mode_attr = f' data-callout="{esc(ckind)}"'
            if ckind in ("ledger", "action"):
                deck_takeaways.append(header_title)
            html_out.append(
                f'<aside class="callout-box {css_cls}"{mode_attr}>'
                f'<div class="callout-header"><span class="callout-icon">{icon}</span>'
                f'<span class="callout-title">{esc(header_title)}</span></div>'
                f'<div class="callout-body">{inner_html}</div></aside>'
            )
            continue

        if stripped.startswith("# "):
            chapter_title = stripped[2:].strip()
            html_out.append(f'<h1 class="chapter-h1">{esc(chapter_title)}</h1>')
            i += 1
            continue

        if stripped.startswith("## "):
            sec_counter += 1
            stitle = stripped[3:].strip()
            sid = f"{chapter_id}-s{sec_counter}"
            subheadings.append((sid, stitle))
            html_out.append(f'<h2 id="{esc(sid)}" class="chapter-h2">{esc(stitle)}</h2>')
            i += 1
            continue

        if stripped.startswith("### "):
            sec_counter += 1
            stitle = stripped[4:].strip()
            sid = f"{chapter_id}-s{sec_counter}"
            html_out.append(f'<h3 id="{esc(sid)}" class="chapter-h3">{esc(stitle)}</h3>')
            i += 1
            continue

        if "|" in stripped and i + 1 < len(lines) and re.match(r"^\|?[\s:-]+\|[\s|:-]+$", lines[i + 1].strip()):
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and "|" in lines[i].strip() and lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            num_cols = set()
            for ci in range(len(headers)):
                col_cells = [r[ci] for r in rows if ci < len(r) and r[ci]]
                if col_cells and all(is_numeric_cell(c) for c in col_cells):
                    num_cols.add(ci)

            th_html = "".join(
                f'<th class="{"num-col" if ci in num_cols else "text-col"}">'
                f'{format_inline(h, facts, glossary, used_facts, errors, chapter_file)}</th>'
                for ci, h in enumerate(headers)
            )
            trs = []
            for r in rows:
                tds = "".join(
                    f'<td class="{"num-col" if ci in num_cols else "text-col"}">'
                    f'{format_inline(c, facts, glossary, used_facts, errors, chapter_file)}</td>'
                    for ci, c in enumerate(r)
                )
                trs.append(f"<tr>{tds}</tr>")
            html_out.append(
                f'<div class="table-wrap"><table class="ob-table"><thead><tr>{th_html}</tr></thead>'
                f'<tbody>{"".join(trs)}</tbody></table></div>'
            )
            continue

        if stripped.startswith("> "):
            q_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            q_body = format_inline(" ".join(q_lines), facts, glossary, used_facts, errors, chapter_file)
            deck_takeaways.append(re.sub(r"<[^>]+>", "", q_body))
            html_out.append(f'<blockquote class="ob-quote">{q_body}</blockquote>')
            continue

        if re.match(r"^[-*]\s+", stripped):
            items = []
            while i < len(lines) and re.match(r"^[-*]\s+", lines[i].strip()):
                item_txt = re.sub(r"^[-*]\s+", "", lines[i].strip())
                items.append(f"<li>{format_inline(item_txt, facts, glossary, used_facts, errors, chapter_file)}</li>")
                i += 1
            html_out.append(f'<ul class="ob-list">{"".join(items)}</ul>')
            continue

        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_txt = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"<li>{format_inline(item_txt, facts, glossary, used_facts, errors, chapter_file)}</li>")
                i += 1
            html_out.append(f'<ol class="ob-list">{"".join(items)}</ol>')
            continue

        para_lines = []
        while (
            i < len(lines)
            and lines[i].strip()
            and not lines[i].strip().startswith(("#", "```", ":::", "> ", "- ", "* "))
            and not re.match(r"^\d+\.\s+", lines[i].strip())
            and not re.match(r"^\{\{chart:", lines[i].strip())
        ):
            para_lines.append(lines[i].strip())
            i += 1
        raw_para = " ".join(para_lines)
        formatted = format_inline(raw_para, facts, glossary, used_facts, errors, chapter_file)

        drop_cls = ""
        if not first_para_rendered and not chapter_id.endswith("-box"):
            first_para_rendered = True
            plain_first = re.sub(r"<[^>]+>", "", formatted).strip()
            if plain_first and plain_first[0] not in LOW_STROKE_CHARS and ord(plain_first[0]) > 127:
                drop_cls = ' class="lead-para dropcap-safe"'
            else:
                drop_cls = ' class="lead-para"'
        html_out.append(f"<p{drop_cls}>{formatted}</p>")

    return "\n".join(html_out), chapter_title, subheadings, deck_takeaways


def build_appendix_facts(facts: Dict[str, Dict[str, Any]]) -> str:
    if not facts:
        return ""
    rows = []
    for fid, f in facts.items():
        rows.append(
            f'<tr id="fact-{esc(fid)}">'
            f'<td class="text-col"><code>{esc(fid)}</code></td>'
            f'<td class="num-col"><strong>{esc(f.get("value", ""))}{esc(f.get("unit", ""))}</strong></td>'
            f'<td class="text-col">{esc(f.get("basis", ""))}</td>'
            f'<td class="text-col">{esc(f.get("scope", ""))}</td>'
            f'<td class="text-col">{esc(f.get("source", ""))}</td>'
            f'<td class="text-col"><code>{esc(f.get("snapshot_date", ""))}</code></td>'
            f"</tr>"
        )
    return (
        '<section class="book-chapter appendix-section" id="appendix-facts" data-part="附录">'
        '<div class="chapter-kicker">APPENDIX A · ZERO-HALLUCINATION LEDGER</div>'
        '<h1 class="chapter-h1">附录 A：数字基准与统计口径溯源总表</h1>'
        '<p class="lead-para">本书正文严禁随手编造数字。以下为全书所有定量指标的唯一承重数据源、一句话统计口径、样本范围与快照时间。</p>'
        '<div class="table-wrap"><table class="ob-table"><thead><tr>'
        '<th class="text-col">编号</th><th class="num-col">数值</th><th class="text-col">一句话统计口径 (Basis)</th>'
        '<th class="text-col">样本与边界</th><th class="text-col">一手出处</th><th class="text-col">快照日期</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></section>'
    )


def build_appendix_glossary(glossary: Dict[str, Dict[str, Any]]) -> str:
    if not glossary:
        return ""
    rows = []
    for term, g in glossary.items():
        rows.append(
            f"<tr>"
            f'<td class="text-col"><strong>{esc(term)}</strong></td>'
            f'<td class="text-col">{esc(g.get("plain", ""))}</td>'
            f'<td class="text-col">{esc(g.get("caveat", ""))}</td>'
            f"</tr>"
        )
    return (
        '<section class="book-chapter appendix-section" id="appendix-glossary" data-part="附录">'
        '<div class="chapter-kicker">APPENDIX B · PLAIN-LANGUAGE GLOSSARY</div>'
        '<h1 class="chapter-h1">附录 B：人话术语对照与失真注记</h1>'
        '<div class="table-wrap"><table class="ob-table"><thead><tr>'
        '<th class="text-col">专业术语</th><th class="text-col">一句话人话翻译</th><th class="text-col">严谨性边界 / 常见误读</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></section>'
    )


BOOK_CSS = """
:root {
  --bg-paper: #FAF8F5;
  --bg-surface: #F3EFE8;
  --bg-card: #FFFFFF;
  --ink-primary: #18181B;
  --ink-secondary: #52525B;
  --ink-muted: #71717A;
  --border-subtle: #E5E0D8;
  --brand-orange: #E85D04;
  --brand-orange-soft: #FFF1E6;
  --brand-amber: #D97706;
  --semantic-teal: #0F766E;
  --semantic-teal-soft: #E6F4F1;
  --semantic-indigo: #4338CA;
  --semantic-indigo-soft: #EEF2FF;
  --semantic-crimson: #B91C1C;
  --semantic-crimson-soft: #FEF2F2;
  --font-serif: "Source Han Serif SC", "Noto Serif CJK SC", "Songti SC", Georgia, serif;
  --font-sans: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans CJK SC", "Inter", sans-serif;
  --font-mono: "JetBrains Mono", "SF Mono", Consolas, monospace;
}
[data-theme="dark"] {
  --bg-paper: #111113;
  --bg-surface: #1A1A1E;
  --bg-card: #1F1F24;
  --ink-primary: #F4F4F5;
  --ink-secondary: #A1A1AA;
  --ink-muted: #71717A;
  --border-subtle: #2E2E34;
  --brand-orange: #FB8500;
  --brand-orange-soft: #2D1B08;
  --semantic-teal-soft: #0D2926;
  --semantic-indigo-soft: #1B1A36;
  --semantic-crimson-soft: #2E1215;
}
[data-theme="swiss"] {
  --bg-paper: #FFFFFF;
  --bg-surface: #F4F4F5;
  --bg-card: #FFFFFF;
  --border-subtle: #E4E4E7;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg-paper);
  color: var(--ink-primary);
  font-family: var(--font-serif);
  font-size: 17px;
  line-height: 1.84;
  -webkit-font-smoothing: antialiased;
}
.progress-rail {
  position: fixed; top: 0; left: 0; right: 0; height: 3px; z-index: 100; background: transparent;
}
.progress-bar {
  height: 100%; width: 0%; background: var(--brand-orange); transition: width 0.1s linear;
}
.topbar {
  position: sticky; top: 0; z-index: 90;
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 24px; background: var(--bg-paper);
  border-bottom: 1px solid var(--border-subtle);
  font-family: var(--font-sans); font-size: 13px;
}
.topbar-brand { display: flex; align-items: center; gap: 10px; font-weight: 700; }
.orange-dot { width: 10px; height: 10px; border-radius: 50%; background: var(--brand-orange); display: inline-block; }
.topbar-controls { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ctrl-btn {
  border: 1px solid var(--border-subtle); background: var(--bg-card); color: var(--ink-primary);
  padding: 5px 11px; border-radius: 6px; font-size: 12px; cursor: pointer; font-family: var(--font-sans);
}
.ctrl-btn.active { border-color: var(--brand-orange); color: var(--brand-orange); font-weight: 700; background: var(--brand-orange-soft); }
.layout-shell { display: grid; grid-template-columns: 280px minmax(0, 1fr); max-width: 1220px; margin: 0 auto; }
.sidebar {
  position: sticky; top: 53px; height: calc(100vh - 53px); overflow-y: auto;
  padding: 24px 18px 48px 20px; border-right: 1px solid var(--border-subtle);
  font-family: var(--font-sans); font-size: 13px;
}
.toc-part { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: var(--brand-orange); margin: 18px 0 6px; }
.toc-link { display: block; color: var(--ink-secondary); text-decoration: none; padding: 5px 8px; border-radius: 5px; line-height: 1.4; }
.toc-link:hover, .toc-link.active { color: var(--ink-primary); background: var(--bg-surface); font-weight: 600; }
.toc-sub { padding-left: 18px; font-size: 12px; color: var(--ink-muted); }
.main-reader { padding: 42px 48px 96px; max-width: 820px; }
.book-cover {
  padding: 48px 40px; border-radius: 14px; background: var(--bg-card);
  border: 1px solid var(--border-subtle); border-left: 6px solid var(--brand-orange);
  margin-bottom: 56px; font-family: var(--font-sans);
}
.cover-series { font-size: 12px; font-weight: 700; letter-spacing: 0.1em; color: var(--brand-orange); text-transform: uppercase; }
.cover-title { font-size: 36px; line-height: 1.22; margin: 12px 0; font-weight: 800; letter-spacing: -0.02em; }
.cover-subtitle { font-size: 18px; color: var(--ink-secondary); line-height: 1.55; margin-bottom: 24px; }
.cover-meta { display: flex; flex-wrap: wrap; gap: 16px; font-size: 12.5px; color: var(--ink-muted); border-top: 1px solid var(--border-subtle); padding-top: 16px; font-family: var(--font-mono); }
.book-chapter { margin-bottom: 72px; padding-top: 16px; border-top: 1px solid var(--border-subtle); }
.chapter-kicker { font-family: var(--font-mono); font-size: 11.5px; font-weight: 700; color: var(--brand-orange); letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 6px; }
.chapter-h1 { font-family: var(--font-sans); font-size: 28px; line-height: 1.3; margin: 0 0 24px; font-weight: 800; break-after: avoid; }
.chapter-h2 { font-family: var(--font-sans); font-size: 20px; line-height: 1.4; margin: 38px 0 14px; font-weight: 700; padding-bottom: 6px; border-bottom: 1px solid var(--border-subtle); break-after: avoid; }
.chapter-h3 { font-family: var(--font-sans); font-size: 16.5px; margin: 26px 0 10px; font-weight: 700; break-after: avoid; }
p { margin: 0 0 1.15em; text-align: justify; }
.dropcap-safe::first-letter {
  float: left; font-size: 3.1em; line-height: 0.88; padding-right: 10px; padding-top: 4px;
  font-weight: 700; color: var(--brand-orange); font-family: var(--font-serif);
}
.ob-list { margin: 0 0 1.25em; padding-left: 1.4em; }
.ob-list li { margin-bottom: 0.45em; }
.ob-quote {
  margin: 22px 0; padding: 14px 20px; border-left: 4px solid var(--brand-orange);
  background: var(--bg-surface); border-radius: 0 8px 8px 0; font-style: normal; color: var(--ink-primary);
}
.callout-box {
  margin: 26px 0; padding: 18px 22px; border-radius: 10px; border: 1px solid var(--border-subtle);
  background: var(--bg-card); break-inside: avoid; font-family: var(--font-sans); font-size: 15px; line-height: 1.72;
}
.callout-header { display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 14.5px; margin-bottom: 10px; }
.callout-analogy { border-left: 4px solid var(--brand-amber); }
.callout-ledger { border-left: 4px solid var(--brand-orange); background: var(--brand-orange-soft); }
.callout-rejected { border-left: 4px solid var(--semantic-indigo); background: var(--semantic-indigo-soft); }
.callout-action { border-left: 4px solid var(--semantic-teal); background: var(--semantic-teal-soft); }
.callout-warning { border-left: 4px solid var(--semantic-crimson); background: var(--semantic-crimson-soft); }
.figure-card { margin: 28px 0; break-inside: avoid; }
.table-wrap { overflow-x: auto; margin: 24px 0; break-inside: avoid; }
.ob-table { width: 100%; border-collapse: collapse; font-family: var(--font-sans); font-size: 13.5px; font-variant-numeric: tabular-nums; }
.ob-table th { border-top: 2px solid var(--ink-primary); border-bottom: 1px solid var(--ink-primary); padding: 9px 12px; font-weight: 700; background: var(--bg-surface); }
.ob-table td { border-bottom: 1px solid var(--border-subtle); padding: 9px 12px; vertical-align: top; }
.text-col { text-align: left; }
.num-col { text-align: right; font-family: var(--font-mono); }
.code-block { position: relative; margin: 20px 0; background: #18181B; color: #F4F4F5; border-radius: 8px; padding: 16px 18px; overflow-x: auto; font-family: var(--font-mono); font-size: 13px; line-height: 1.6; break-inside: avoid; }
.code-lang { position: absolute; top: 8px; right: 12px; font-size: 10.5px; color: #A1A1AA; text-transform: uppercase; }
code { font-family: var(--font-mono); font-size: 0.88em; background: var(--bg-surface); padding: 2px 5px; border-radius: 4px; }
.code-block code { background: transparent; padding: 0; color: inherit; }
.fact-pill {
  display: inline-block; font-family: var(--font-mono); font-size: 10.5px; font-weight: 700;
  color: var(--brand-orange); background: var(--brand-orange-soft); padding: 0 5px;
  border-radius: 4px; margin-left: 3px; text-decoration: none; vertical-align: super; line-height: 1.4;
}
.term-pill { border-bottom: 1px dashed var(--brand-orange); cursor: help; text-decoration: none; }
body[data-mode="skim"] .book-chapter > p:not(.lead-para),
body[data-mode="skim"] .book-chapter > ul,
body[data-mode="skim"] .book-chapter > .code-block { display: none; }
body[data-mode="action"] .book-chapter > p:not(.lead-para),
body[data-mode="action"] .callout-analogy,
body[data-mode="action"] .callout-rejected { display: none; }
.search-modal {
  display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.48); z-index: 200;
  align-items: flex-start; justify-content: center; padding-top: 10vh; font-family: var(--font-sans);
}
.search-modal.open { display: flex; }
.search-dialog { width: min(620px, 92vw); background: var(--bg-card); border-radius: 12px; padding: 18px; border: 1px solid var(--border-subtle); box-shadow: 0 20px 50px rgba(0,0,0,0.25); }
.search-input { width: 100%; padding: 11px 14px; font-size: 15px; border: 1px solid var(--border-subtle); border-radius: 8px; background: var(--bg-paper); color: var(--ink-primary); }
.search-results { max-height: 340px; overflow-y: auto; margin-top: 12px; }
.search-hit { display: block; padding: 10px; border-radius: 6px; text-decoration: none; color: var(--ink-primary); border-bottom: 1px solid var(--border-subtle); font-size: 13px; }
.search-hit:hover { background: var(--bg-surface); }
.fact-popover {
  position: fixed; z-index: 180; max-width: 340px; background: var(--bg-card); color: var(--ink-primary);
  border: 1px solid var(--brand-orange); border-radius: 8px; padding: 12px 14px;
  box-shadow: 0 10px 28px rgba(0,0,0,0.16); font-family: var(--font-sans); font-size: 12.5px; line-height: 1.55; display: none;
}
@media (max-width: 900px) {
  .layout-shell { grid-template-columns: 1fr; }
  .sidebar { display: none; }
  .main-reader { padding: 24px 18px 64px; }
}
@media print {
  @page { size: A4; margin: 22mm 20mm 24mm 20mm; }
  body { background: #FFFFFF !important; color: #18181B !important; font-size: 10.5pt; line-height: 1.72; }
  .topbar, .sidebar, .progress-rail, .search-modal, .fact-popover { display: none !important; }
  .layout-shell { display: block; max-width: 100%; }
  .main-reader { max-width: 100%; padding: 0; }
  .book-chapter { page-break-before: always; border-top: none; }
  body[data-mode] .book-chapter > * { display: block !important; }
}
"""

BOOK_JS = """
(function() {
  const bar = document.getElementById('progressBar');
  window.addEventListener('scroll', () => {
    const h = document.documentElement;
    const pct = (h.scrollTop / Math.max(1, h.scrollHeight - h.clientHeight)) * 100;
    if (bar) bar.style.width = pct.toFixed(1) + '%';
  });

  document.querySelectorAll('[data-set-mode]').forEach(btn => {
    btn.addEventListener('click', () => {
      document.body.setAttribute('data-mode', btn.dataset.setMode);
      document.querySelectorAll('[data-set-mode]').forEach(b => b.classList.toggle('active', b === btn));
    });
  });

  document.querySelectorAll('[data-set-theme]').forEach(btn => {
    btn.addEventListener('click', () => {
      document.documentElement.setAttribute('data-theme', btn.dataset.setTheme);
      document.querySelectorAll('[data-set-theme]').forEach(b => b.classList.toggle('active', b === btn));
    });
  });

  const modal = document.getElementById('searchModal');
  const input = document.getElementById('searchInput');
  const results = document.getElementById('searchResults');
  const openBtn = document.getElementById('openSearchBtn');
  function toggleSearch(open) {
    modal.classList.toggle('open', open);
    if (open) { input.value = ''; input.focus(); results.innerHTML = ''; }
  }
  if (openBtn) openBtn.addEventListener('click', () => toggleSearch(true));
  modal.addEventListener('click', e => { if (e.target === modal) toggleSearch(false); });
  document.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); toggleSearch(true); }
    if (e.key === 'Escape') toggleSearch(false);
  });

  const blocks = Array.from(document.querySelectorAll('.book-chapter h1, .book-chapter h2, .book-chapter p, .callout-box'));
  input.addEventListener('input', () => {
    const q = input.value.trim().toLowerCase();
    if (q.length < 2) { results.innerHTML = ''; return; }
    const hits = [];
    for (const el of blocks) {
      const txt = el.textContent || '';
      if (txt.toLowerCase().includes(q)) {
        const chap = el.closest('.book-chapter');
        const targetId = el.id || (chap ? chap.id : '');
        hits.push({ id: targetId, snippet: txt.slice(0, 110) });
        if (hits.length >= 12) break;
      }
    }
    results.innerHTML = hits.map(h =>
      `<a class="search-hit" href="#${h.id}">${h.snippet.replace(/</g, '&lt;')}...</a>`
    ).join('') || '<div class="search-hit">未找到匹配内容</div>';
    results.querySelectorAll('a').forEach(a => a.addEventListener('click', () => toggleSearch(false)));
  });

  const pop = document.getElementById('factPopover');
  document.querySelectorAll('.fact-pill').forEach(pill => {
    pill.addEventListener('mouseenter', e => {
      pop.innerHTML = `<strong>数据溯源 ${pill.textContent}</strong><br>` +
        `<b>口径：</b>${pill.dataset.basis}<br>` +
        `<b>范围：</b>${pill.dataset.scope || '全样本'}<br>` +
        `<b>出处：</b>${pill.dataset.source} (${pill.dataset.date})`;
      pop.style.display = 'block';
      const r = e.target.getBoundingClientRect();
      pop.style.left = Math.min(window.innerWidth - 360, Math.max(12, r.left)) + 'px';
      pop.style.top = (r.bottom + 8) + 'px';
    });
    pill.addEventListener('mouseleave', () => { pop.style.display = 'none'; });
  });
})();
"""


def write_epub(
    epub_path: Path,
    meta: Dict[str, Any],
    compiled_chapters: List[Dict[str, Any]],
    appendix_facts_html: str,
    appendix_glossary_html: str,
) -> None:
    book_uuid = str(uuid.uuid4())
    title = meta.get("title", "橙皮书")
    author = meta.get("author", "Orange Book Forge")
    lang = meta.get("language", "zh-CN")

    all_sections = list(compiled_chapters)
    if appendix_facts_html:
        all_sections.append({"id": "appendix-facts", "title": "附录 A：数字基准与口径溯源总表", "html": appendix_facts_html})
    if appendix_glossary_html:
        all_sections.append({"id": "appendix-glossary", "title": "附录 B：人话术语对照表", "html": appendix_glossary_html})

    with zipfile.ZipFile(epub_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>'
            "</container>",
        )
        zf.writestr(
            "OEBPS/style.css",
            "body{font-family:serif;line-height:1.75;color:#18181B;margin:1em;}"
            "h1,h2,h3{font-family:sans-serif;color:#18181B;} .chapter-kicker{color:#E85D04;font-size:0.8em;font-weight:bold;}"
            ".callout-box{border-left:3px solid #E85D04;padding:0.6em 1em;margin:1em 0;background:#FAF8F5;}"
            "table{width:100%;border-collapse:collapse;margin:1em 0;font-size:0.9em;} th,td{border:1px solid #DDD;padding:6px;}",
        )

        manifest_items = [
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
            '<item id="css" href="style.css" media-type="text/css"/>',
        ]
        spine_items = []
        nav_lis = []

        for idx, sec in enumerate(all_sections):
            fname = f"chap_{idx:02d}.xhtml"
            item_id = f"c{idx:02d}"
            manifest_items.append(f'<item id="{item_id}" href="{fname}" media-type="application/xhtml+xml" properties="svg"/>')
            spine_items.append(f'<itemref idref="{item_id}"/>')
            nav_lis.append(f'<li><a href="{fname}">{esc(sec["title"])}</a></li>')
            xhtml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                f'<!DOCTYPE html><html xmlns="{XHTML_NS}" xml:lang="zh">'
                f'<head><title>{esc(sec["title"])}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>'
                f'<body>{sec["html"]}</body></html>'
            )
            zf.writestr(f"OEBPS/{fname}", xhtml)

        nav_doc = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f'<!DOCTYPE html><html xmlns="{XHTML_NS}" xmlns:epub="{EPUB_OPS_NS}">'
            f"<head><title>{esc(title)}</title></head><body>"
            f'<nav epub:type="toc" id="toc"><h1>目录</h1><ol>{"".join(nav_lis)}</ol></nav>'
            "</body></html>"
        )
        zf.writestr("OEBPS/nav.xhtml", nav_doc)

        opf = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f'<package xmlns="{OPF_NS}" version="3.0" unique-identifier="uid">'
            f'<metadata xmlns:dc="{DC_NS}">'
            f'<dc:identifier id="uid">urn:uuid:{book_uuid}</dc:identifier>'
            f"<dc:title>{esc(title)}</dc:title>"
            f"<dc:creator>{esc(author)}</dc:creator>"
            f"<dc:language>{esc(lang)}</dc:language>"
            f'<meta property="dcterms:modified">{dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}</meta>'
            "</metadata>"
            f'<manifest>{"".join(manifest_items)}</manifest>'
            f'<spine>{"".join(spine_items)}</spine>'
            "</package>"
        )
        zf.writestr("OEBPS/content.opf", opf)


def write_magazine_deck(
    deck_path: Path,
    meta: Dict[str, Any],
    compiled_chapters: List[Dict[str, Any]],
    charts: Dict[str, str],
) -> None:
    slides = [
        f'<section class="slide cover-slide"><div class="kicker">ORANGE BOOK EXECUTIVE DECK · {esc(meta.get("domain_lens", "DEEP DIVE"))}</div>'
        f'<h1>{esc(meta.get("title", "橙皮书"))}</h1><p class="sub">{esc(meta.get("subtitle", ""))}</p>'
        f'<div class="meta">{esc(meta.get("author", "Orange Book Forge"))} · {esc(meta.get("version", "v1.0"))}</div></section>'
    ]
    chart_list = list(charts.values())
    for idx, ch in enumerate(compiled_chapters):
        bullets = "".join(f"<li>{esc(t)}</li>" for t in ch.get("takeaways", [])[:4])
        if not bullets:
            bullets = f"<li>{esc(ch.get('summary', ch['title']))}</li>"
        chart_slot = f'<div class="slide-chart">{chart_list[idx]}</div>' if idx < len(chart_list) else ""
        slides.append(
            f'<section class="slide"><div class="kicker">{esc(ch.get("part", "CHAPTER"))} · SLIDE {idx + 2}</div>'
            f'<h2>{esc(ch["title"])}</h2><div class="slide-grid"><ul>{bullets}</ul>{chart_slot}</div></section>'
        )

    deck_html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>{esc(meta.get("title", ""))} - 16:9 Deck</title>
<style>
  body {{ margin:0; background:#18181B; color:#18181B; font-family:-apple-system,"PingFang SC",sans-serif; }}
  .slide {{ width:min(1120px,96vw); aspect-ratio:16/9; margin:28px auto; background:#FAF8F5; border-radius:14px;
            padding:48px 56px; box-sizing:border-box; border-left:8px solid #E85D04; display:flex; flex-direction:column; justify-content:center; }}
  .kicker {{ font-family:monospace; color:#E85D04; font-weight:700; font-size:13px; letter-spacing:0.08em; text-transform:uppercase; }}
  h1 {{ font-size:44px; margin:14px 0; line-height:1.2; }}
  h2 {{ font-size:28px; margin:10px 0 22px; border-bottom:1px solid #E5E0D8; padding-bottom:10px; }}
  .sub {{ font-size:20px; color:#52525B; }}
  .slide-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:28px; align-items:center; }}
  ul {{ font-size:17px; line-height:1.7; padding-left:20px; }}
  li {{ margin-bottom:10px; }}
  @media print {{ @page {{ size: 16in 9in; margin:0; }} body {{ background:#FFF; }} .slide {{ width:100%; margin:0; page-break-after:always; border-radius:0; }} }}
</style></head><body>{"".join(slides)}</body></html>"""
    deck_path.write_text(deck_html, encoding="utf-8")


def try_export_pdf(html_path: Path, pdf_path: Path) -> bool:
    candidates = [
        "google-chrome",
        "chromium",
        "chromium-browser",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for bin_name in candidates:
        resolved = shutil.which(bin_name) or (bin_name if Path(bin_name).exists() else None)
        if resolved:
            cmd = [
                resolved,
                "--headless",
                "--disable-gpu",
                f"--print-to-pdf={pdf_path}",
                "--no-pdf-header-footer",
                html_path.resolve().as_uri(),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0 and pdf_path.exists():
                return True
    return False


def build_project(project_dir: Path, export_all: bool = True) -> Path:
    book_meta = json.loads((project_dir / "book.json").read_text(encoding="utf-8"))
    facts_list = json.loads((project_dir / "facts.json").read_text(encoding="utf-8"))
    facts: Dict[str, Dict[str, Any]] = {item["id"]: item for item in facts_list}

    glossary_path = project_dir / "glossary.json"
    glossary_list = json.loads(glossary_path.read_text(encoding="utf-8")) if glossary_path.exists() else []
    glossary: Dict[str, Dict[str, Any]] = {item["term"]: item for item in glossary_list}

    charts: Dict[str, str] = {}
    charts_dir = project_dir / "charts"
    if charts_dir.exists():
        for cfile in sorted(charts_dir.glob("*.json")):
            cspec = json.loads(cfile.read_text(encoding="utf-8"))
            charts[cfile.stem] = render_chart(cspec)
        for sfile in sorted(charts_dir.glob("*.svg")):
            charts[sfile.stem] = sfile.read_text(encoding="utf-8")

    errors: List[str] = []
    used_facts: List[str] = []
    compiled_chapters: List[Dict[str, Any]] = []
    total_chars = 0

    for idx, ch_entry in enumerate(book_meta.get("chapters", [])):
        ch_path = project_dir / ch_entry["file"]
        raw_md = ch_path.read_text(encoding="utf-8")
        total_chars += len(re.sub(r"\s+", "", raw_md))
        ch_id = ch_entry.get("id", f"ch-{idx:02d}")
        part_name = ch_entry.get("part", "正文")
        body_html, h1_title, subs, takeaways = convert_markdown_chapter(
            raw_md, ch_id, ch_entry["file"], facts, glossary, charts, used_facts, errors
        )
        section_html = (
            f'<section class="book-chapter" id="{esc(ch_id)}" data-part="{esc(part_name)}">'
            f'<div class="chapter-kicker">{esc(part_name)}</div>'
            f"{body_html}</section>"
        )
        compiled_chapters.append(
            {
                "id": ch_id,
                "part": part_name,
                "title": ch_entry.get("title", h1_title),
                "summary": ch_entry.get("summary", ""),
                "subs": subs,
                "takeaways": takeaways,
                "html": section_html,
            }
        )

    if errors:
        for err in errors:
            print(f"[BUILD ERROR] {err}", file=sys.stderr)
        raise SystemExit(1)

    appendix_facts_html = build_appendix_facts(facts)
    appendix_glossary_html = build_appendix_glossary(glossary)

    toc_parts: List[str] = []
    current_part = None
    for ch in compiled_chapters:
        if ch["part"] != current_part:
            current_part = ch["part"]
            toc_parts.append(f'<div class="toc-part">{esc(current_part)}</div>')
        toc_parts.append(f'<a class="toc-link" href="#{esc(ch["id"])}">{esc(ch["title"])}</a>')
        for sid, stitle in ch["subs"]:
            toc_parts.append(f'<a class="toc-link toc-sub" href="#{esc(sid)}">{esc(stitle)}</a>')
    if appendix_facts_html or appendix_glossary_html:
        toc_parts.append('<div class="toc-part">附录与溯源基线</div>')
        if appendix_facts_html:
            toc_parts.append('<a class="toc-link" href="#appendix-facts">附录 A：数字基准与口径总表</a>')
        if appendix_glossary_html:
            toc_parts.append('<a class="toc-link" href="#appendix-glossary">附录 B：人话术语对照表</a>')

    est_minutes = max(5, round(total_chars / 450))
    slug = book_meta.get("slug", "orange-book")
    dist_dir = project_dir / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)

    full_html = f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="warm">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(book_meta.get("title", "橙皮书"))} · 橙皮书系列</title>
  <style>{BOOK_CSS}</style>
</head>
<body data-mode="deep">
  <div class="progress-rail"><div class="progress-bar" id="progressBar"></div></div>
  <header class="topbar">
    <div class="topbar-brand"><span class="orange-dot"></span><span>{esc(book_meta.get("title", "橙皮书"))}</span></div>
    <div class="topbar-controls">
      <button class="ctrl-btn" id="openSearchBtn" title="快捷键 Cmd/Ctrl+K">🔍 检索 (⌘K)</button>
      <button class="ctrl-btn" data-set-mode="skim">⚡ 3分钟速览</button>
      <button class="ctrl-btn active" data-set-mode="deep">📖 完整精读</button>
      <button class="ctrl-btn" data-set-mode="action">🛠️ 实操清单</button>
      <button class="ctrl-btn active" data-set-theme="warm">🍊 暖纸</button>
      <button class="ctrl-btn" data-set-theme="dark">🌑 暗夜</button>
      <button class="ctrl-btn" data-set-theme="swiss">📄 印刷</button>
      <button class="ctrl-btn" onclick="window.print()">🖨️ 导出 PDF</button>
    </div>
  </header>
  <div class="layout-shell">
    <nav class="sidebar" aria-label="全书目录">{"".join(toc_parts)}</nav>
    <main class="main-reader">
      <section class="book-cover">
        <div class="cover-series">ORANGE BOOK SERIES · {esc(book_meta.get("domain_lens", "PRACTITIONER GUIDE"))}</div>
        <h1 class="cover-title">{esc(book_meta.get("title", "橙皮书"))}</h1>
        <div class="cover-subtitle">{esc(book_meta.get("subtitle", ""))}</div>
        <div class="cover-meta">
          <span>作者：{esc(book_meta.get("author", "Orange Book Forge"))}</span>
          <span>版本：{esc(book_meta.get("version", "v1.0"))}</span>
          <span>篇幅：{total_chars:,} 字（约 {est_minutes} 分钟）</span>
          <span>锁死数据点：{len(used_facts)}/{len(facts)} 条已核验</span>
        </div>
      </section>
      {"".join(c["html"] for c in compiled_chapters)}
      {appendix_facts_html}
      {appendix_glossary_html}
    </main>
  </div>
  <div class="search-modal" id="searchModal">
    <div class="search-dialog">
      <input type="text" class="search-input" id="searchInput" placeholder="输入关键词、数字编号（如 F01）或术语检索全书...">
      <div class="search-results" id="searchResults"></div>
    </div>
  </div>
  <div class="fact-popover" id="factPopover"></div>
  <script>{BOOK_JS}</script>
</body>
</html>"""

    html_out_path = dist_dir / f"{slug}-orange-book.html"
    html_out_path.write_text(full_html, encoding="utf-8")
    print(f"[build_orange_book] HTML Living Book -> {html_out_path}")

    if export_all:
        epub_path = dist_dir / f"{slug}-orange-book.epub"
        write_epub(epub_path, book_meta, compiled_chapters, appendix_facts_html, appendix_glossary_html)
        print(f"[build_orange_book] EPUB 3 E-Book    -> {epub_path}")

        deck_path = dist_dir / f"{slug}-magazine-deck.html"
        write_magazine_deck(deck_path, book_meta, compiled_chapters, charts)
        print(f"[build_orange_book] 16:9 Launch Deck -> {deck_path}")

        pdf_path = dist_dir / f"{slug}-orange-book.pdf"
        if try_export_pdf(html_out_path, pdf_path):
            print(f"[build_orange_book] Print-Ready PDF  -> {pdf_path}")
        else:
            print("[build_orange_book] Note: Headless Chrome not detected; open HTML and click '导出 PDF' for A4 vector PDF.")

    return html_out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile an Orange Book workspace into HTML, EPUB, Deck, and PDF.")
    parser.add_argument("--project-dir", type=Path, required=True, help="Path to book project directory.")
    parser.add_argument("--export-all", action="store_true", default=True, help="Export EPUB, 16:9 Deck, and PDF.")
    args = parser.parse_args()
    build_project(args.project_dir, export_all=args.export_all)


if __name__ == "__main__":
    main()
