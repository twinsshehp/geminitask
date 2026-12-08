#!/usr/bin/env python3
"""
Orange Book Mechanical Quality Gate & Four-Layer Anti-Slop Linter.

Enforces 4 deterministic quality gates ("能写成函数的规则绝不留在手册里"):
  Gate 1: Fact Ledger Integrity (facts.json completeness + naked statistic interception)
  Gate 2: 4-Layer De-Slop Audit (banned AI clichés, mechanical syntax, bold quota, em-dash density)
  Gate 3: Orange Book Signature Architecture (analogy distortion, counter-intuitive ledger,
          rejected-alternatives box, 10-minute verification action)
  Gate 4: Compiled HTML & SVG Sanity (unresolved placeholders, broken anchors, SVG viewBox)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List


BANNED_SLOP_PHRASES = [
    "赋能",
    "抓手",
    "生态闭环",
    "降维打击",
    "打通任督二脉",
    "心智占领",
    "组合拳",
    "值得注意的是",
    "需要指出的是",
    "不言而喻",
    "众所周知",
    "毋庸置疑",
    "显而易见",
    "总而言之",
    "综上所述",
    "一言以蔽之",
    "正如前文所述",
    "让我们来看看",
    "接下来我们将探讨",
    "是一把双刃剑",
    "机遇与挑战并存",
    "日新月异",
    "蓬勃发展",
    "未来可期",
]


def strip_fenced_code(md: str) -> str:
    return re.sub(r"```[\s\S]*?```", "", md)


def lint_project(project_dir: Path) -> int:
    fails: List[str] = []
    warns: List[str] = []

    book_file = project_dir / "book.json"
    facts_file = project_dir / "facts.json"
    if not book_file.exists() or not facts_file.exists():
        print("[FAIL] 缺少 book.json 或 facts.json，违反橙皮书先锁数据再动笔铁律。")
        return 2

    book = json.loads(book_file.read_text(encoding="utf-8"))
    facts_list = json.loads(facts_file.read_text(encoding="utf-8"))
    facts: Dict[str, Dict[str, Any]] = {}

    for entry in facts_list:
        fid = entry.get("id", "")
        if not fid:
            fails.append("[Gate 1] facts.json 存在缺少 id 的记录。")
            continue
        facts[fid] = entry
        basis = str(entry.get("basis", "")).strip()
        if len(basis) < 12:
            fails.append(f"[Gate 1] 数据 {fid} 的统计口径 (basis) 少于 12 字（写不出一句完整口径的数字严禁使用）: '{basis}'")
        if not entry.get("source"):
            fails.append(f"[Gate 1] 数据 {fid} 缺少一手出处 (source)。")
        if not entry.get("snapshot_date"):
            warns.append(f"[Gate 1] 数据 {fid} 缺少快照日期 (snapshot_date)。")
        if not entry.get("verified", False):
            fails.append(f"[Gate 1] 数据 {fid} 的 verified 位为 false。")

    chapters = book.get("chapters", [])
    for idx, ch in enumerate(chapters):
        cpath = project_dir / ch["file"]
        if not cpath.exists():
            fails.append(f"[Gate 3] 章节文件不存在: {ch['file']}")
            continue
        raw = cpath.read_text(encoding="utf-8")
        clean = strip_fenced_code(raw)
        fname = ch["file"]

        for m in re.finditer(r"\{\{fact:([A-Za-z0-9_-]+)\}\}", clean):
            fid = m.group(1)
            if fid not in facts:
                fails.append(f"[Gate 1] {fname} 引用了未在 facts.json 登记的编号 {{{{fact:{fid}}}}}")

        for lineno, line in enumerate(clean.splitlines(), start=1):
            s = line.strip()
            if not s or s.startswith(("#", "|", ":::")):
                continue
            line_no_facts = re.sub(r"\{\{fact:[A-Za-z0-9_-]+\}\}", "FACT_OK", s)
            for num_m in re.finditer(r"\b\d+(?:\.\d+)?\s*(?:%|倍|亿元|万美元|亿美元)\b", line_no_facts):
                if "FACT_OK" not in line_no_facts:
                    warns.append(
                        f"[Gate 1] {fname}:{lineno} 检测到疑似未绑定 facts.json 的裸统计数字 '{num_m.group(0)}'，请核实并改用 {{{{fact:ID}}}}。"
                    )

        for phrase in BANNED_SLOP_PHRASES:
            if phrase in clean:
                fails.append(f"[Gate 2] {fname} 命中 AI 塑料黑话禁词: '{phrase}'")

        not_only_hits = len(re.findall(r"不仅[^。！？\n]{1,40}而且", clean))
        if not_only_hits > 1:
            warns.append(f"[Gate 2] {fname} 出现 {not_only_hits} 处『不仅…而且…』机械递进句式。")

        not_but_hits = len(re.findall(r"不是[^。！？\n]{1,35}而是", clean))
        if not_but_hits > 2:
            warns.append(f"[Gate 2] {fname} 出现 {not_but_hits} 处『不是…而是…』AI 演讲腔（建议全章不超过 1-2 处）。")

        prose_no_callouts = "\n".join(
            ln for ln in clean.splitlines() if not ln.strip().startswith((":::", "|", "#"))
        )
        bold_count = len(re.findall(r"\*\*[^*]+\*\*", prose_no_callouts))
        if bold_count > 6:
            warns.append(f"[Gate 2] {fname} 正文加粗达 {bold_count} 处（配额上限为 6 处，满篇加粗等于没有重点）。")

        char_len = max(1, len(re.sub(r"\s+", "", clean)))
        emdash_count = clean.count("——")
        if (emdash_count / char_len) * 1000 > 3.2:
            warns.append(f"[Gate 2] {fname} 破折号密度过高（{emdash_count} 处 / {char_len} 字，上限 3 处/千字）。")

        is_core_chapter = idx > 0 and "epilogue" not in fname and "appendix" not in fname
        if is_core_chapter:
            if ":::analogy" not in clean:
                warns.append(f"[Gate 3] 核心章节 {fname} 缺少 :::analogy（日常类比 + 类比失真边界）模块。")
            elif "失真" not in clean and "边界" not in clean:
                warns.append(f"[Gate 3] {fname} 的 :::analogy 未明确指出『类比在哪失真』。")
            if ":::rejected" not in clean:
                warns.append(f"[Gate 3] 核心章节 {fname} 缺少 :::rejected《他们本来想这么做，后来没做》反设计模块。")
            if ":::ledger" not in clean and "|" not in clean:
                warns.append(f"[Gate 3] 核心章节 {fname} 缺少 :::ledger 反直觉账本或定量对比表。")
            if ":::action" not in clean:
                warns.append(f"[Gate 3] 核心章节 {fname} 缺少 :::action 十分钟可验证动作模块。")

    slug = book.get("slug", "orange-book")
    dist_html = project_dir / "dist" / f"{slug}-orange-book.html"
    if dist_html.exists():
        hcontent = dist_html.read_text(encoding="utf-8")
        leftover = re.findall(r"\{\{(?:fact|chart|term):[^}]+\}\}", hcontent)
        if leftover:
            fails.append(f"[Gate 4] 编译产物 HTML 存在未解析的模板标签: {leftover[:5]}")
        ids = set(re.findall(r'\bid="([^"]+)"', hcontent))
        for href in re.findall(r'\bhref="#([^"]+)"', hcontent):
            if href and href not in ids:
                fails.append(f"[Gate 4] HTML 内部锚点断链: #{href}")
        for svg_tag in re.findall(r"<svg\b[^>]*>", hcontent):
            if "viewBox=" not in svg_tag:
                fails.append("[Gate 4] 存在缺少 viewBox 属性的 <svg> 图表，移动端与印刷将裁切。")

    score = max(0, 100 - len(fails) * 15 - len(warns) * 3)
    print("=" * 64)
    print(f"🍊 ORANGE BOOK QUALITY GATE REPORT | Score: {score}/100")
    print(f"   FAIL: {len(fails)}   WARN: {len(warns)}   Verified Facts: {len(facts)}")
    print("=" * 64)
    for f in fails:
        print(f"  ❌ {f}")
    for w in warns:
        print(f"  ⚠️  {w}")
    if not fails and not warns:
        print("  ✅ 四道门禁全部满分通过！可交付出版级产物。")

    return 1 if fails else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Lint an Orange Book workspace against all 4 quality gates.")
    parser.add_argument("--project-dir", type=Path, required=True, help="Path to book project directory.")
    args = parser.parse_args()
    sys.exit(lint_project(args.project_dir))


if __name__ == "__main__":
    main()
