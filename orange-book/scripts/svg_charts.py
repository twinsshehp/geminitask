#!/usr/bin/env python3
"""
Orange Book Pure-SVG Chart & Mechanism Diagram Engine (Zero Dependencies).

Supports 8 publication-grade chart archetypes:
  1. hbar      - Horizontal bar chart (positive & negative value safe, highlight bar)
  2. dumbbell  - Before/After or Claimed/Measured gap dumbbell chart
  3. waterfall - Step-by-step cost/value ledger waterfall chart
  4. quadrant  - 2x2 trade-off positioning matrix
  5. flow      - Multi-stage mechanism / pipeline flow diagram
  6. timeline  - Chronological milestone / phase progression diagram
  7. stack     - Layered architecture / dependency anatomy stack
  8. matrix    - Multi-criteria visual decision comparison matrix

Usage:
  python3 svg_charts.py spec.json -o chart.svg
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Any, Dict, List

SVG_NS = "http" + "://www.w3.org/2000/svg"

PALETTE = {
    "bg": "#FFFFFF",
    "surface": "#FAF8F5",
    "ink": "#18181B",
    "secondary": "#52525B",
    "muted": "#A1A1AA",
    "grid": "#E7E5E4",
    "orange": "#E85D04",
    "orange_soft": "#FFF0E6",
    "amber": "#F48C06",
    "teal": "#0F766E",
    "teal_soft": "#E6F4F1",
    "crimson": "#B91C1C",
    "crimson_soft": "#FEE2E2",
    "neutral_bar": "#CBD5E1",
    "indigo": "#4338CA",
}

FONT_SANS = '-apple-system, "PingFang SC", "Noto Sans CJK SC", "Inter", sans-serif'
FONT_MONO = '"JetBrains Mono", "SF Mono", Consolas, monospace'


def esc(text: Any) -> str:
    return html.escape(str(text if text is not None else ""))


def est_text_width(text: str, font_size: float) -> float:
    width = 0.0
    for ch in str(text):
        width += font_size * (1.02 if ord(ch) > 127 else 0.58)
    return width


def clamp_x(x: float, text: str, font_size: float, anchor: str = "middle", lo: float = 18.0, hi: float = 742.0) -> float:
    w = est_text_width(text, font_size)
    if anchor == "middle":
        return max(lo + w / 2.0, min(hi - w / 2.0, x))
    if anchor == "end":
        return max(lo + w, min(hi, x))
    return max(lo, min(hi - w, x))


def wrap_header_footer(
    body_svg: str,
    spec: Dict[str, Any],
    width: int,
    body_top: int,
    body_height: int,
) -> str:
    exhibit = spec.get("exhibit", "")
    title = spec.get("title", "图表结论标题")
    subtitle = spec.get("subtitle", "")
    source = spec.get("source", "")
    total_h = body_top + body_height + 46

    exhibit_badge = ""
    title_x = 28
    if exhibit:
        badge_w = max(72, int(est_text_width(exhibit, 11) + 20))
        exhibit_badge = (
            f'<rect x="28" y="20" width="{badge_w}" height="22" rx="4" fill="{PALETTE["orange_soft"]}"/>'
            f'<text x="{28 + badge_w / 2:.1f}" y="35" text-anchor="middle" '
            f'font-family=\'{FONT_MONO}\' font-size="11" font-weight="700" fill="{PALETTE["orange"]}">{esc(exhibit)}</text>'
        )
        title_y = 64
    else:
        title_y = 40

    subtitle_y = title_y + 22
    footer_y = body_top + body_height + 28

    parts = [
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {width} {total_h}" '
        f'width="100%" role="img" aria-label="{esc(title)}" '
        f'style="background:{PALETTE["bg"]};border:1px solid {PALETTE["grid"]};border-radius:10px;display:block;">',
        f'<rect x="0" y="0" width="{width}" height="{total_h}" rx="10" fill="{PALETTE["bg"]}"/>',
        f'<rect x="0" y="0" width="5" height="{total_h}" fill="{PALETTE["orange"]}"/>',
        exhibit_badge,
        f'<text x="{title_x}" y="{title_y}" font-family=\'{FONT_SANS}\' font-size="16.5" '
        f'font-weight="700" fill="{PALETTE["ink"]}">{esc(title)}</text>',
    ]
    if subtitle:
        parts.append(
            f'<text x="{title_x}" y="{subtitle_y}" font-family=\'{FONT_SANS}\' font-size="12" '
            f'fill="{PALETTE["secondary"]}">{esc(subtitle)}</text>'
        )
    parts.append(f'<line x1="28" y1="{body_top - 12}" x2="{width - 28}" y2="{body_top - 12}" stroke="{PALETTE["grid"]}" stroke-width="1"/>')
    parts.append(body_svg)
    parts.append(f'<line x1="28" y1="{body_top + body_height + 8}" x2="{width - 28}" y2="{body_top + body_height + 8}" stroke="{PALETTE["grid"]}" stroke-width="1"/>')
    if source:
        parts.append(
            f'<text x="28" y="{footer_y}" font-family=\'{FONT_SANS}\' font-size="11" '
            f'fill="{PALETTE["muted"]}">{esc(source)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def _render_hbar(spec: Dict[str, Any], width: int, top: int) -> tuple[str, int]:
    items: List[Dict[str, Any]] = spec.get("data", [])
    if not items:
        return "", 80
    unit = spec.get("unit", "")
    vals = [float(it.get("value", 0)) for it in items]
    vmin = min(0.0, min(vals))
    vmax = max(0.0, max(vals))
    span = (vmax - vmin) if (vmax - vmin) != 0 else 1.0

    label_w = 190
    plot_l = 28 + label_w
    plot_r = width - 92
    plot_w = plot_r - plot_l
    row_h = 38
    body_h = len(items) * row_h + 28

    def x_pos(v: float) -> float:
        return plot_l + ((v - vmin) / span) * plot_w

    zero_x = x_pos(0.0)
    out = []
    for tick_frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        tv = vmin + span * tick_frac
        tx = x_pos(tv)
        out.append(f'<line x1="{tx:.1f}" y1="{top}" x2="{tx:.1f}" y2="{top + len(items) * row_h}" stroke="{PALETTE["grid"]}" stroke-dasharray="3,3" stroke-width="1"/>')
        out.append(
            f'<text x="{tx:.1f}" y="{top + len(items) * row_h + 18}" text-anchor="middle" '
            f'font-family=\'{FONT_MONO}\' font-size="10.5" fill="{PALETTE["muted"]}">{tv:g}{esc(unit)}</text>'
        )

    out.append(f'<line x1="{zero_x:.1f}" y1="{top - 4}" x2="{zero_x:.1f}" y2="{top + len(items) * row_h + 2}" stroke="{PALETTE["secondary"]}" stroke-width="1.4"/>')

    for idx, it in enumerate(items):
        val = float(it.get("value", 0))
        cy = top + idx * row_h + row_h / 2.0
        bar_y = cy - 11
        vx = x_pos(val)
        bx = min(zero_x, vx)
        bw = max(2.0, abs(vx - zero_x))
        highlight = bool(it.get("highlight", False))
        if val < 0:
            fill = PALETTE["crimson"] if highlight else "#E11D48"
        else:
            fill = PALETTE["orange"] if highlight else PALETTE["neutral_bar"]

        label_weight = "700" if highlight else "500"
        label_color = PALETTE["ink"] if highlight else PALETTE["secondary"]
        out.append(
            f'<text x="{plot_l - 12}" y="{cy + 4:.1f}" text-anchor="end" '
            f'font-family=\'{FONT_SANS}\' font-size="12.5" font-weight="{label_weight}" fill="{label_color}">{esc(it.get("label", ""))}</text>'
        )
        out.append(f'<rect x="{bx:.1f}" y="{bar_y:.1f}" width="{bw:.1f}" height="22" rx="4" fill="{fill}"/>')

        val_text = it.get("display", f"{val:g}{unit}")
        if val >= 0:
            tx = clamp_x(vx + 8, str(val_text), 12, anchor="start", lo=plot_l, hi=width - 20)
            anchor = "start"
        else:
            tx = clamp_x(vx - 8, str(val_text), 12, anchor="end", lo=24, hi=plot_r)
            anchor = "end"
        out.append(
            f'<text x="{tx:.1f}" y="{cy + 4:.1f}" text-anchor="{anchor}" '
            f'font-family=\'{FONT_MONO}\' font-size="12" font-weight="700" fill="{PALETTE["ink"] if highlight else PALETTE["secondary"]}">{esc(val_text)}</text>'
        )
    return "\n".join(out), body_h


def _render_dumbbell(spec: Dict[str, Any], width: int, top: int) -> tuple[str, int]:
    items: List[Dict[str, Any]] = spec.get("data", [])
    if not items:
        return "", 80
    unit = spec.get("unit", "")
    from_label = spec.get("from_label", "基准值")
    to_label = spec.get("to_label", "实测值")
    all_vals = [float(it["from"]) for it in items] + [float(it["to"]) for it in items]
    vmin = min(0.0, min(all_vals))
    vmax = max(all_vals) * 1.12 if max(all_vals) > 0 else 1.0
    span = (vmax - vmin) or 1.0

    plot_l = 215
    plot_r = width - 78
    plot_w = plot_r - plot_l
    row_h = 42
    legend_h = 26
    body_h = legend_h + len(items) * row_h + 24

    def x_pos(v: float) -> float:
        return plot_l + ((v - vmin) / span) * plot_w

    out = [
        f'<circle cx="{plot_l}" cy="{top + 8}" r="5" fill="{PALETTE["muted"]}"/>',
        f'<text x="{plot_l + 10}" y="{top + 12}" font-family=\'{FONT_SANS}\' font-size="11.5" fill="{PALETTE["secondary"]}">{esc(from_label)}</text>',
        f'<circle cx="{plot_l + 120}" cy="{top + 8}" r="5.5" fill="{PALETTE["orange"]}"/>',
        f'<text x="{plot_l + 130}" y="{top + 12}" font-family=\'{FONT_SANS}\' font-size="11.5" font-weight="600" fill="{PALETTE["ink"]}">{esc(to_label)}</text>',
    ]
    start_y = top + legend_h
    for idx, it in enumerate(items):
        v1 = float(it["from"])
        v2 = float(it["to"])
        x1, x2 = x_pos(v1), x_pos(v2)
        cy = start_y + idx * row_h + row_h / 2.0
        out.append(f'<line x1="{plot_l}" y1="{cy:.1f}" x2="{plot_r}" y2="{cy:.1f}" stroke="{PALETTE["grid"]}" stroke-width="1"/>')
        out.append(
            f'<text x="{plot_l - 14}" y="{cy + 4:.1f}" text-anchor="end" '
            f'font-family=\'{FONT_SANS}\' font-size="12.5" font-weight="600" fill="{PALETTE["ink"]}">{esc(it.get("label", ""))}</text>'
        )
        out.append(f'<line x1="{x1:.1f}" y1="{cy:.1f}" x2="{x2:.1f}" y2="{cy:.1f}" stroke="{PALETTE["orange"]}" stroke-width="3"/>')
        out.append(f'<circle cx="{x1:.1f}" cy="{cy:.1f}" r="5.5" fill="{PALETTE["muted"]}"/>')
        out.append(f'<circle cx="{x2:.1f}" cy="{cy:.1f}" r="6.5" fill="{PALETTE["orange"]}"/>')
        delta = v2 - v1
        sign = "+" if delta > 0 else ""
        badge = it.get("delta_label", f"{sign}{delta:g}{unit}")
        mid_x = clamp_x((x1 + x2) / 2.0, badge, 11, anchor="middle", lo=plot_l, hi=plot_r)
        out.append(
            f'<text x="{mid_x:.1f}" y="{cy - 9:.1f}" text-anchor="middle" '
            f'font-family=\'{FONT_MONO}\' font-size="11" font-weight="700" fill="{PALETTE["orange"]}">{esc(badge)}</text>'
        )
    return "\n".join(out), body_h


def _render_waterfall(spec: Dict[str, Any], width: int, top: int) -> tuple[str, int]:
    steps: List[Dict[str, Any]] = spec.get("data", [])
    if not steps:
        return "", 100
    unit = spec.get("unit", "")
    running = 0.0
    computed = []
    vals_seen = [0.0]
    for st in steps:
        kind = st.get("kind", "delta")
        v = float(st.get("value", 0))
        if kind == "total":
            start, end = 0.0, (v if "value" in st else running)
            running = end
        else:
            start, end = running, running + v
            running = end
        computed.append((st, kind, start, end, v))
        vals_seen.extend([start, end])

    ymin = min(0.0, min(vals_seen))
    ymax = max(vals_seen)
    pad = (ymax - ymin) * 0.16 or 1.0
    ymin_p = ymin - (pad * 0.4 if ymin < 0 else 0.0)
    ymax_p = ymax + pad
    span = (ymax_p - ymin_p) or 1.0

    plot_l, plot_r = 56, width - 36
    plot_h = 220
    plot_b = top + plot_h

    def y_pos(v: float) -> float:
        return plot_b - ((v - ymin_p) / span) * plot_h

    zero_y = y_pos(0.0)
    col_w = (plot_r - plot_l) / len(computed)
    bar_w = min(58.0, col_w * 0.58)

    out = [f'<line x1="{plot_l}" y1="{zero_y:.1f}" x2="{plot_r}" y2="{zero_y:.1f}" stroke="{PALETTE["secondary"]}" stroke-width="1.3"/>']
    prev_end_y = None
    prev_x_right = None
    for idx, (st, kind, s_val, e_val, raw_v) in enumerate(computed):
        cx = plot_l + idx * col_w + col_w / 2.0
        bx = cx - bar_w / 2.0
        y1, y2 = y_pos(s_val), y_pos(e_val)
        by = min(y1, y2)
        bh = max(3.0, abs(y2 - y1))
        if kind == "total":
            fill = PALETTE["ink"] if idx == 0 else PALETTE["orange"]
        elif raw_v >= 0:
            fill = PALETTE["teal"]
        else:
            fill = PALETTE["crimson"]

        if prev_end_y is not None and prev_x_right is not None:
            out.append(
                f'<line x1="{prev_x_right:.1f}" y1="{prev_end_y:.1f}" x2="{bx:.1f}" y2="{prev_end_y:.1f}" '
                f'stroke="{PALETTE["muted"]}" stroke-dasharray="3,3" stroke-width="1.1"/>'
            )
        out.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="{fill}"/>')

        if kind == "total":
            v_str = f"{e_val:g}{unit}"
        else:
            sign = "+" if raw_v > 0 else ""
            v_str = f"{sign}{raw_v:g}{unit}"
        ty = by - 7 if (kind == "total" or raw_v >= 0) else (by + bh + 14)
        tx = clamp_x(cx, v_str, 11.5, anchor="middle", lo=plot_l - 10, hi=plot_r + 10)
        out.append(
            f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" '
            f'font-family=\'{FONT_MONO}\' font-size="11.5" font-weight="700" fill="{fill}">{esc(v_str)}</text>'
        )
        lx = clamp_x(cx, st.get("label", ""), 11.5, anchor="middle", lo=24, hi=width - 24)
        out.append(
            f'<text x="{lx:.1f}" y="{plot_b + 22}" text-anchor="middle" '
            f'font-family=\'{FONT_SANS}\' font-size="11.5" font-weight="600" fill="{PALETTE["ink"]}">{esc(st.get("label", ""))}</text>'
        )
        prev_end_y = y2
        prev_x_right = bx + bar_w

    return "\n".join(out), plot_h + 38


def _render_quadrant(spec: Dict[str, Any], width: int, top: int) -> tuple[str, int]:
    pts: List[Dict[str, Any]] = spec.get("data", [])
    x_label = spec.get("x_label", "横轴维度 →")
    y_label = spec.get("y_label", "↑ 纵轴维度")
    q_labels = spec.get("quadrants", ["高Y·低X", "高Y·高X（甜点区）", "低Y·低X", "低Y·高X"])
    plot_l, plot_r = 74, width - 48
    plot_w = plot_r - plot_l
    plot_h = 260
    mid_x = plot_l + plot_w / 2.0
    mid_y = top + plot_h / 2.0

    out = [
        f'<rect x="{plot_l}" y="{top}" width="{plot_w / 2:.1f}" height="{plot_h / 2:.1f}" fill="{PALETTE["surface"]}"/>',
        f'<rect x="{mid_x:.1f}" y="{top}" width="{plot_w / 2:.1f}" height="{plot_h / 2:.1f}" fill="{PALETTE["orange_soft"]}"/>',
        f'<rect x="{plot_l}" y="{mid_y:.1f}" width="{plot_w / 2:.1f}" height="{plot_h / 2:.1f}" fill="#F8FAFC"/>',
        f'<rect x="{mid_x:.1f}" y="{mid_y:.1f}" width="{plot_w / 2:.1f}" height="{plot_h / 2:.1f}" fill="{PALETTE["surface"]}"/>',
        f'<rect x="{plot_l}" y="{top}" width="{plot_w}" height="{plot_h}" fill="none" stroke="{PALETTE["grid"]}" stroke-width="1.2"/>',
        f'<line x1="{mid_x:.1f}" y1="{top}" x2="{mid_x:.1f}" y2="{top + plot_h}" stroke="{PALETTE["muted"]}" stroke-dasharray="4,4"/>',
        f'<line x1="{plot_l}" y1="{mid_y:.1f}" x2="{plot_r}" y2="{mid_y:.1f}" stroke="{PALETTE["muted"]}" stroke-dasharray="4,4"/>',
        f'<text x="{plot_l + 12}" y="{top + 20}" font-family=\'{FONT_SANS}\' font-size="11" fill="{PALETTE["muted"]}">{esc(q_labels[0])}</text>',
        f'<text x="{plot_r - 12}" y="{top + 20}" text-anchor="end" font-family=\'{FONT_SANS}\' font-size="11" font-weight="700" fill="{PALETTE["orange"]}">{esc(q_labels[1])}</text>',
        f'<text x="{plot_l + 12}" y="{top + plot_h - 10}" font-family=\'{FONT_SANS}\' font-size="11" fill="{PALETTE["muted"]}">{esc(q_labels[2])}</text>',
        f'<text x="{plot_r - 12}" y="{top + plot_h - 10}" text-anchor="end" font-family=\'{FONT_SANS}\' font-size="11" fill="{PALETTE["muted"]}">{esc(q_labels[3])}</text>',
        f'<text x="{mid_x:.1f}" y="{top + plot_h + 24}" text-anchor="middle" font-family=\'{FONT_SANS}\' font-size="12" font-weight="600" fill="{PALETTE["secondary"]}">{esc(x_label)}</text>',
        f'<text x="26" y="{mid_y:.1f}" text-anchor="middle" transform="rotate(-90 26 {mid_y:.1f})" font-family=\'{FONT_SANS}\' font-size="12" font-weight="600" fill="{PALETTE["secondary"]}">{esc(y_label)}</text>',
    ]
    for pt in pts:
        xv = max(0.0, min(100.0, float(pt.get("x", 50))))
        yv = max(0.0, min(100.0, float(pt.get("y", 50))))
        px = plot_l + (xv / 100.0) * plot_w
        py = top + plot_h - (yv / 100.0) * plot_h
        hi = bool(pt.get("highlight", False))
        fill = PALETTE["orange"] if hi else PALETTE["ink"]
        r = 7.5 if hi else 5.5
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r}" fill="{fill}" stroke="#FFFFFF" stroke-width="2"/>')
        lbl = str(pt.get("label", ""))
        lx = clamp_x(px, lbl, 12, anchor="middle", lo=plot_l + 6, hi=plot_r - 6)
        ly = py - 12 if py > top + 28 else py + 20
        out.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-family=\'{FONT_SANS}\' '
            f'font-size="12" font-weight="{"700" if hi else "500"}" fill="{fill}">{esc(lbl)}</text>'
        )
    return "\n".join(out), plot_h + 34


def _render_flow(spec: Dict[str, Any], width: int, top: int) -> tuple[str, int]:
    nodes: List[Dict[str, Any]] = spec.get("data", [])
    if not nodes:
        return "", 90
    n = len(nodes)
    pad_x = 28
    gap = 18
    avail = width - 2 * pad_x - (n - 1) * gap
    box_w = avail / n
    box_h = 104

    out = []
    for i, nd in enumerate(nodes):
        bx = pad_x + i * (box_w + gap)
        by = top + 6
        hi = bool(nd.get("highlight", False))
        fill = PALETTE["orange_soft"] if hi else PALETTE["surface"]
        stroke = PALETTE["orange"] if hi else PALETTE["grid"]
        out.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{box_h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        step_tag = nd.get("step", f"STEP {i + 1}")
        out.append(
            f'<text x="{bx + 12:.1f}" y="{by + 22:.1f}" font-family=\'{FONT_MONO}\' font-size="10.5" '
            f'font-weight="700" fill="{PALETTE["orange"] if hi else PALETTE["muted"]}">{esc(step_tag)}</text>'
        )
        out.append(
            f'<text x="{bx + 12:.1f}" y="{by + 46:.1f}" font-family=\'{FONT_SANS}\' font-size="13.5" '
            f'font-weight="700" fill="{PALETTE["ink"]}">{esc(nd.get("label", ""))}</text>'
        )
        desc = str(nd.get("detail", ""))
        if desc:
            mid = len(desc) // 2 if len(desc) > 14 else len(desc)
            line1, line2 = (desc[:mid], desc[mid:]) if len(desc) > 14 else (desc, "")
            out.append(f'<text x="{bx + 12:.1f}" y="{by + 68:.1f}" font-family=\'{FONT_SANS}\' font-size="11" fill="{PALETTE["secondary"]}">{esc(line1)}</text>')
            if line2:
                out.append(f'<text x="{bx + 12:.1f}" y="{by + 84:.1f}" font-family=\'{FONT_SANS}\' font-size="11" fill="{PALETTE["secondary"]}">{esc(line2)}</text>')
        if i < n - 1:
            ax1 = bx + box_w + 2
            ax2 = bx + box_w + gap - 4
            ay = by + box_h / 2.0
            out.append(f'<line x1="{ax1:.1f}" y1="{ay:.1f}" x2="{ax2:.1f}" y2="{ay:.1f}" stroke="{PALETTE["orange"]}" stroke-width="2"/>')
            out.append(f'<polygon points="{ax2:.1f},{ay - 4:.1f} {ax2 + 5:.1f},{ay:.1f} {ax2:.1f},{ay + 4:.1f}" fill="{PALETTE["orange"]}"/>')
    return "\n".join(out), box_h + 20


def _render_timeline(spec: Dict[str, Any], width: int, top: int) -> tuple[str, int]:
    events: List[Dict[str, Any]] = spec.get("data", [])
    if not events:
        return "", 80
    row_h = 56
    rail_x = 132
    body_h = len(events) * row_h + 12
    out = [f'<line x1="{rail_x}" y1="{top + 10}" x2="{rail_x}" y2="{top + body_h - 18}" stroke="{PALETTE["grid"]}" stroke-width="2.5"/>']
    for idx, ev in enumerate(events):
        cy = top + idx * row_h + 22
        hi = bool(ev.get("highlight", False))
        dot_fill = PALETTE["orange"] if hi else PALETTE["ink"]
        out.append(
            f'<text x="{rail_x - 18}" y="{cy + 4}" text-anchor="end" font-family=\'{FONT_MONO}\' '
            f'font-size="12" font-weight="700" fill="{dot_fill}">{esc(ev.get("time", ""))}</text>'
        )
        out.append(f'<circle cx="{rail_x}" cy="{cy}" r="{6.5 if hi else 5}" fill="{dot_fill}" stroke="#FFFFFF" stroke-width="2"/>')
        out.append(
            f'<text x="{rail_x + 20}" y="{cy + 4}" font-family=\'{FONT_SANS}\' font-size="13.5" '
            f'font-weight="700" fill="{PALETTE["ink"]}">{esc(ev.get("label", ""))}</text>'
        )
        if ev.get("detail"):
            out.append(
                f'<text x="{rail_x + 20}" y="{cy + 23}" font-family=\'{FONT_SANS}\' font-size="11.5" '
                f'fill="{PALETTE["secondary"]}">{esc(ev.get("detail", ""))}</text>'
            )
    return "\n".join(out), body_h


def _render_stack(spec: Dict[str, Any], width: int, top: int) -> tuple[str, int]:
    layers: List[Dict[str, Any]] = spec.get("data", [])
    if not layers:
        return "", 90
    layer_h = 54
    gap = 10
    box_l, box_w = 36, width - 72
    out = []
    for idx, ly in enumerate(layers):
        by = top + idx * (layer_h + gap)
        hi = bool(ly.get("highlight", False))
        fill = PALETTE["orange_soft"] if hi else PALETTE["surface"]
        stroke = PALETTE["orange"] if hi else PALETTE["grid"]
        out.append(f'<rect x="{box_l}" y="{by}" width="{box_w}" height="{layer_h}" rx="7" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        tag = ly.get("tag", f"L{len(layers) - idx}")
        out.append(
            f'<rect x="{box_l + 12}" y="{by + 14}" width="64" height="26" rx="4" '
            f'fill="{PALETTE["orange"] if hi else PALETTE["ink"]}"/>'
        )
        out.append(
            f'<text x="{box_l + 44}" y="{by + 31}" text-anchor="middle" font-family=\'{FONT_MONO}\' '
            f'font-size="11" font-weight="700" fill="#FFFFFF">{esc(tag)}</text>'
        )
        out.append(
            f'<text x="{box_l + 90}" y="{by + 25}" font-family=\'{FONT_SANS}\' font-size="13.5" '
            f'font-weight="700" fill="{PALETTE["ink"]}">{esc(ly.get("label", ""))}</text>'
        )
        out.append(
            f'<text x="{box_l + 90}" y="{by + 43}" font-family=\'{FONT_SANS}\' font-size="11.5" '
            f'fill="{PALETTE["secondary"]}">{esc(ly.get("detail", ""))}</text>'
        )
    body_h = len(layers) * (layer_h + gap)
    return "\n".join(out), body_h


def _render_matrix(spec: Dict[str, Any], width: int, top: int) -> tuple[str, int]:
    cols: List[str] = spec.get("columns", [])
    rows: List[Dict[str, Any]] = spec.get("data", [])
    if not cols or not rows:
        return "", 90
    first_w = 180
    col_w = (width - 56 - first_w) / len(cols)
    row_h = 38
    out = [f'<rect x="28" y="{top}" width="{width - 56}" height="34" rx="5" fill="{PALETTE["surface"]}"/>']
    for ci, cname in enumerate(cols):
        cx = 28 + first_w + ci * col_w + col_w / 2.0
        out.append(
            f'<text x="{cx:.1f}" y="{top + 22}" text-anchor="middle" font-family=\'{FONT_SANS}\' '
            f'font-size="12" font-weight="700" fill="{PALETTE["ink"]}">{esc(cname)}</text>'
        )
    for ri, row in enumerate(rows):
        ry = top + 34 + ri * row_h
        hi = bool(row.get("highlight", False))
        if hi:
            out.append(f'<rect x="28" y="{ry}" width="{width - 56}" height="{row_h}" fill="{PALETTE["orange_soft"]}"/>')
        out.append(f'<line x1="28" y1="{ry + row_h}" x2="{width - 28}" y2="{ry + row_h}" stroke="{PALETTE["grid"]}"/>')
        out.append(
            f'<text x="40" y="{ry + 24}" font-family=\'{FONT_SANS}\' font-size="12.5" '
            f'font-weight="{"700" if hi else "500"}" fill="{PALETTE["orange"] if hi else PALETTE["ink"]}">{esc(row.get("label", ""))}</text>'
        )
        scores = row.get("values", [])
        for ci in range(len(cols)):
            cx = 28 + first_w + ci * col_w + col_w / 2.0
            cell = scores[ci] if ci < len(scores) else "-"
            out.append(
                f'<text x="{cx:.1f}" y="{ry + 24}" text-anchor="middle" font-family=\'{FONT_MONO}\' '
                f'font-size="12" font-weight="{"700" if hi else "500"}" fill="{PALETTE["ink"]}">{esc(cell)}</text>'
            )
    return "\n".join(out), 34 + len(rows) * row_h + 12


RENDERERS = {
    "hbar": _render_hbar,
    "dumbbell": _render_dumbbell,
    "waterfall": _render_waterfall,
    "quadrant": _render_quadrant,
    "flow": _render_flow,
    "timeline": _render_timeline,
    "stack": _render_stack,
    "matrix": _render_matrix,
}


def render_chart(spec: Dict[str, Any]) -> str:
    width = int(spec.get("width", 760))
    chart_type = spec.get("type", "hbar")
    if chart_type not in RENDERERS:
        raise ValueError(f"Unsupported chart type '{chart_type}'. Valid types: {sorted(RENDERERS)}")
    body_top = 104 if spec.get("exhibit") else 82
    body_svg, body_h = RENDERERS[chart_type](spec, width, body_top)
    return wrap_header_footer(body_svg, spec, width, body_top, body_h)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render an Orange Book SVG chart from JSON spec.")
    parser.add_argument("spec", type=Path, help="Path to chart JSON specification file.")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output SVG file path.")
    args = parser.parse_args()

    spec_data = json.loads(args.spec.read_text(encoding="utf-8"))
    svg_content = render_chart(spec_data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(svg_content, encoding="utf-8")
    print(f"[svg_charts] Rendered {spec_data.get('type', 'hbar')} chart -> {args.output}")


if __name__ == "__main__":
    main()
