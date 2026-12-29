"""Animated conceptual figure renderer using Pillow and Matplotlib."""

from __future__ import annotations

import io
import math
import textwrap
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from backend.config import VISUAL_THEMES
from backend.motion_curves import ease_enter, ease_pop, window
from backend.animated_scenes import (
    render_animated_chain_reaction,
    render_animated_impact_recoil,
    render_animated_swing_fail,
    render_animated_tipping_fail,
)
from backend.cutaway_scenes import (
    render_cutaway_camera_dive,
    render_cutaway_cross_section,
    render_cutaway_heart_pressure,
    render_cutaway_slowmo_fracture,
)
from backend.roblox_scenes import (
    render_roblox_obby_jump,
    render_roblox_physics_fail,
    render_roblox_real_world_sim,
    render_roblox_speed_ramp,
)


_FONT_CACHE: dict[tuple[bool, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}

_BOLD_CANDIDATES = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\calibrib.ttf",
    r"C:\Windows\Fonts\DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
_REG_CANDIDATES = [
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
    r"C:\Windows\Fonts\DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
_MONO_CANDIDATES = [
    r"C:\Windows\Fonts\consolab.ttf",
    r"C:\Windows\Fonts\consola.ttf",
    r"C:\Windows\Fonts\courbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
]


def load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = (bold if not mono else True, size if not mono else -size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = _MONO_CANDIDATES if mono else (_BOLD_CANDIDATES if bold else _REG_CANDIDATES)
    for path in candidates:
        if Path(path).exists():
            try:
                font = ImageFont.truetype(path, size=size)
                _FONT_CACHE[key] = font
                return font
            except Exception:
                continue
    font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def blend(c1: str, c2: str, t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    return (
        int(r1 + (r2 - r1) * t),
        int(g1 + (g2 - g1) * t),
        int(b1 + (b2 - b1) * t),
    )


def ease_out_cubic(t: float) -> float:
    # Upgraded to Cutaway Lab signature curve: cubic-bezier(0.16, 1, 0.3, 1)
    return ease_enter(t)


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int, max_lines: int = 3) -> list[str]:
    text = " ".join(str(text or "").split())
    if not text:
        return []
    words = text.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if bbox[2] - bbox[0] <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
            if len(lines) >= max_lines - 1:
                break
    if current and len(lines) < max_lines:
        remaining_idx = sum(len(l.split()) for l in lines)
        leftover = " ".join(words[remaining_idx:])
        lines.append(leftover if leftover else current)
    if len(lines) == max_lines:
        # Truncate cleanly if still wider than box
        last = lines[-1]
        while last and (draw.textbbox((0, 0), last, font=font)[2] > max_width):
            parts = last.split(" ")
            if len(parts) <= 1:
                last = last[:-4].rstrip() + "..."
                break
            parts.pop()
            last = " ".join(parts) + "..."
        lines[-1] = last
    return lines


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: tuple[int, int, int],
    width: int = 4,
    head_len: float = 15.0,
) -> None:
    draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
    angle = math.atan2(y2 - y1, x2 - x1)
    wing1 = (
        x2 - head_len * math.cos(angle - math.pi / 6.2),
        y2 - head_len * math.sin(angle - math.pi / 6.2),
    )
    wing2 = (
        x2 - head_len * math.cos(angle + math.pi / 6.2),
        y2 - head_len * math.sin(angle + math.pi / 6.2),
    )
    draw.polygon([(x2, y2), wing1, wing2], fill=color)


def _draw_header(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    w: int,
    h: int,
    heading: str,
    subtitle: str,
    scene_index: int,
    scene_total: int,
    scene_title: str,
    vertical: bool,
    minimal_chrome: bool = False,
) -> int:
    pad_x = int(w * 0.06)
    top_y = int(h * 0.045)

    accent = hex_to_rgb(theme["accent"])
    muted = hex_to_rgb(theme["muted"])
    ink = hex_to_rgb(theme["ink"])
    border = hex_to_rgb(theme["border"])

    head_y = top_y
    if not minimal_chrome:
        # Step counter only on structured infographic slides, omitted on cinematic film scenes
        f_meta = load_font(20 if not vertical else 22, bold=True)
        counter = f"{scene_index:02d} / {scene_total:02d}"
        draw.text((pad_x, top_y), counter, font=f_meta, fill=accent)
        label = scene_title.upper()
        c_w = draw.textbbox((0, 0), counter, font=f_meta)[2]
        draw.text((pad_x + c_w + 18, top_y), label, font=f_meta, fill=muted)

        line_y = top_y + (34 if not vertical else 38)
        draw.line([(pad_x, line_y), (w - pad_x, line_y)], fill=border, width=2)
        draw.line([(pad_x, line_y), (pad_x + 72, line_y)], fill=accent, width=4)
        head_y = line_y + 18
    else:
        # Subtle editorial accent rule only (explainer-video "no slide chrome" principle)
        draw.rectangle([pad_x, top_y, pad_x + 48, top_y + 5], fill=accent)
        head_y = top_y + 16

    f_head = load_font(44 if not vertical else 46, bold=True)
    f_sub = load_font(22 if not vertical else 24, bold=False)

    h_lines = wrap_lines(draw, heading, f_head, w - pad_x * 2, max_lines=2)
    for ln in h_lines:
        draw.text((pad_x, head_y), ln, font=f_head, fill=ink)
        head_y += 50 if not vertical else 54

    if subtitle:
        s_lines = wrap_lines(draw, subtitle, f_sub, w - pad_x * 2, max_lines=2)
        for ln in s_lines:
            draw.text((pad_x, head_y + 3), ln, font=f_sub, fill=muted)
            head_y += 28

    return head_y + (16 if minimal_chrome else (22 if not vertical else 30))


def _draw_footer_note(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    w: int,
    bottom_y: int,
    note: str,
) -> None:
    if not note:
        return
    f_note = load_font(19, bold=False)
    pad_x = int(w * 0.06)
    muted = hex_to_rgb(theme["muted"])
    accent2 = hex_to_rgb(theme["accent2"])
    draw.ellipse([pad_x, bottom_y + 7, pad_x + 10, bottom_y + 17], fill=accent2)
    draw.text((pad_x + 20, bottom_y), note[:110], font=f_note, fill=muted)


def _render_title_card(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    fig: dict[str, Any],
    w: int,
    h: int,
    t: float,
    vertical: bool,
) -> None:
    pad_x = int(w * 0.08)
    accent = hex_to_rgb(theme["accent"])
    accent2 = hex_to_rgb(theme["accent2"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])
    surface = hex_to_rgb(theme["surface"])
    border = hex_to_rgb(theme["border"])

    # Geometric architectural graphic on right (16:9) or top (9:16)
    p = ease_out_cubic(min(1.0, t * 1.4))
    if not vertical:
        cx, cy = int(w * 0.80), int(h * 0.43)
        for idx, (rad, col, width) in enumerate(
            [(170, border, 3), (122, accent2, 4), (74, accent, 5)]
        ):
            r = int(rad * (0.72 + 0.28 * p))
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=width)
        # Connected concept dots around orbit
        for k in range(4):
            ang = -math.pi / 4 + k * (math.pi / 2) + (1 - p) * 0.4
            px = cx + int(122 * math.cos(ang))
            py = cy + int(122 * math.sin(ang))
            draw.ellipse([px - 10, py - 10, px + 10, py + 10], fill=accent if k % 2 == 0 else accent2)
        draw.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=ink)
        text_max_w = int(w * 0.60)
        start_y = int(h * 0.20)
    else:
        cx, cy = int(w * 0.50), int(h * 0.19)
        for rad, col, width in [(115, border, 3), (80, accent2, 4), (48, accent, 4)]:
            r = int(rad * (0.75 + 0.25 * p))
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=width)
        draw.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=accent)
        text_max_w = w - pad_x * 2
        start_y = int(h * 0.34)

    # Accent bar
    bar_w = int(96 * p)
    draw.rectangle([pad_x, start_y, pad_x + bar_w, start_y + 8], fill=accent)

    f_title = load_font(62 if not vertical else 58, bold=True)
    y = start_y + 28
    for ln in wrap_lines(draw, fig.get("heading", ""), f_title, text_max_w, max_lines=3):
        draw.text((pad_x, y), ln, font=f_title, fill=ink)
        y += 70 if not vertical else 66

    subtitle = fig.get("subtitle", "")
    if subtitle:
        f_sub = load_font(28 if not vertical else 27, bold=False)
        y += 12
        for ln in wrap_lines(draw, subtitle, f_sub, text_max_w, max_lines=2):
            draw.text((pad_x, y), ln, font=f_sub, fill=muted)
            y += 38

    items = fig.get("items") or []
    if items:
        f_chip = load_font(20, bold=True)
        f_det = load_font(19, bold=False)
        chip_y = y + 32
        chip_x = pad_x
        for idx, item in enumerate(items[:3]):
            local_t = ease_out_cubic(min(1.0, max(0.0, (t - 0.15 * idx) * 2.0)))
            if local_t <= 0.02:
                continue
            label = str(item.get("label", "")).strip()
            detail = str(item.get("detail", "")).strip()
            txt = f"{label}: {detail}" if detail else label
            tw = draw.textbbox((0, 0), txt, font=f_chip)[2] + 34
            if chip_x + tw > w - pad_x and chip_x > pad_x:
                chip_x = pad_x
                chip_y += 54
            draw.rounded_rectangle(
                [chip_x, chip_y, chip_x + tw, chip_y + 42],
                radius=10,
                fill=surface,
                outline=border,
                width=2,
            )
            draw.text((chip_x + 17, chip_y + 9), label, font=f_chip, fill=accent if idx == 0 else accent2)
            if detail:
                lw = draw.textbbox((0, 0), f"{label}: ", font=f_chip)[2]
                draw.text((chip_x + 17 + lw, chip_y + 10), detail, font=f_det, fill=ink)
            chip_x += tw + 16


def _render_flowchart(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    vertical: bool,
) -> None:
    items = items[:5] if items else [{"label": "Input"}, {"label": "Process"}, {"label": "Output"}]
    n = len(items)
    pad_x = int(w * 0.06)
    area_w = w - pad_x * 2
    area_h = max(180, content_bottom - content_top)

    accent = theme["accent"]
    accent2 = theme["accent2"]
    accent3 = theme["accent3"]
    palette = [accent, accent2, accent3, accent, accent2]
    surface = hex_to_rgb(theme["surface"])
    border = hex_to_rgb(theme["border"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])

    f_num = load_font(18, bold=True)
    f_lbl = load_font(26 if not vertical else 28, bold=True)
    f_det = load_font(20 if not vertical else 22, bold=False)

    if not vertical:
        gap = 46
        box_w = int((area_w - gap * (n - 1)) / n)
        box_h = min(250, int(area_h * 0.72))
        y0 = content_top + (area_h - box_h) // 2
        for i, item in enumerate(items):
            start_t = i / max(1, n + 0.5)
            local = ease_out_cubic((t - start_t) / 0.25)
            if local <= 0.01:
                continue
            x0 = pad_x + i * (box_w + gap)
            offset_y = int((1.0 - local) * 28)
            col = hex_to_rgb(palette[i % len(palette)])
            is_active = (t >= start_t) and (t < (i + 1) / max(1, n + 0.2) or i == n - 1)
            outline_col = col if is_active else border
            draw.rounded_rectangle(
                [x0, y0 + offset_y, x0 + box_w, y0 + box_h + offset_y],
                radius=16,
                fill=surface,
                outline=outline_col,
                width=4 if is_active else 2,
            )
            # Top step badge bar
            draw.rounded_rectangle(
                [x0 + 18, y0 + 18 + offset_y, x0 + 70, y0 + 48 + offset_y],
                radius=8,
                fill=col,
            )
            draw.text((x0 + 32, y0 + 22 + offset_y), f"0{i+1}", font=f_num, fill=hex_to_rgb(theme["bg"]))
            ly = y0 + 68 + offset_y
            for ln in wrap_lines(draw, str(item.get("label", "")), f_lbl, box_w - 36, max_lines=2):
                draw.text((x0 + 18, ly), ln, font=f_lbl, fill=ink)
                ly += 33
            det = str(item.get("detail", ""))
            if det:
                for ln in wrap_lines(draw, det, f_det, box_w - 36, max_lines=3):
                    draw.text((x0 + 18, ly + 8), ln, font=f_det, fill=muted)
                    ly += 27
            if i < n - 1:
                next_start = (i + 1) / max(1, n + 0.5)
                # Animated draw-on connector (extends smoothly across the gap leading into the next box)
                draw_u = ease_enter(window(t, next_start - 0.08, 0.14))
                if draw_u > 0.04:
                    ax1 = x0 + box_w + 6
                    ax_full = x0 + box_w + gap - 6
                    ax2 = ax1 + (ax_full - ax1) * draw_u
                    ay = y0 + box_h // 2 + offset_y
                    _draw_arrow(draw, ax1, ay, ax2, ay, hex_to_rgb(accent), width=4, head_len=14)
    else:
        gap = 38
        box_w = area_w
        box_h = min(135, int((area_h - gap * (n - 1)) / n))
        total_h = n * box_h + (n - 1) * gap
        start_y = content_top + (area_h - total_h) // 2
        for i, item in enumerate(items):
            start_t = i / max(1, n + 0.5)
            local = ease_out_cubic((t - start_t) / 0.25)
            if local <= 0.01:
                continue
            y0 = start_y + i * (box_h + gap) + int((1 - local) * 20)
            col = hex_to_rgb(palette[i % len(palette)])
            draw.rounded_rectangle(
                [pad_x, y0, pad_x + box_w, y0 + box_h],
                radius=16,
                fill=surface,
                outline=col if i == n - 1 else border,
                width=3,
            )
            draw.rounded_rectangle([pad_x + 18, y0 + 22, pad_x + 68, y0 + 54], radius=8, fill=col)
            draw.text((pad_x + 31, y0 + 27), f"0{i+1}", font=f_num, fill=hex_to_rgb(theme["bg"]))
            tx = pad_x + 88
            lbl = wrap_lines(draw, str(item.get("label", "")), f_lbl, box_w - 110, max_lines=1)
            if lbl:
                draw.text((tx, y0 + 20), lbl[0], font=f_lbl, fill=ink)
            det = wrap_lines(draw, str(item.get("detail", "")), f_det, box_w - 110, max_lines=2)
            dy = y0 + 58
            for ln in det:
                draw.text((tx, dy), ln, font=f_det, fill=muted)
                dy += 28
            if i < n - 1 and t >= (i + 1) / max(1, n + 0.5):
                cx = pad_x + box_w // 2
                _draw_arrow(draw, cx, y0 + box_h + 4, cx, y0 + box_h + gap - 4, hex_to_rgb(accent), width=4)


def _render_comparison_bar(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    vertical: bool,
) -> None:
    items = items[:5] if items else [{"label": "Option A", "value": 80}, {"label": "Option B", "value": 55}]
    max_val = max(float(it.get("value", 1) or 1) for it in items)
    pad_x = int(w * 0.06)
    area_w = w - pad_x * 2
    area_h = max(180, content_bottom - content_top)

    surface = hex_to_rgb(theme["surface"])
    border = hex_to_rgb(theme["border"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])
    colors = [theme["accent"], theme["accent2"], theme["accent3"], theme["accent"], theme["accent2"]]

    f_lbl = load_font(23 if not vertical else 25, bold=True)
    f_val = load_font(22 if not vertical else 24, bold=True)
    f_det = load_font(19, bold=False)

    n = len(items)
    row_h = min(92, int(area_h / max(1, n)))
    total_h = row_h * n
    y_start = content_top + (area_h - total_h) // 2
    label_col_w = int(area_w * (0.28 if not vertical else 0.34))
    bar_x = pad_x + label_col_w + 18
    bar_max_w = area_w - label_col_w - (110 if not vertical else 95)

    for i, item in enumerate(items):
        ry = y_start + i * row_h
        val = max(0.0, float(item.get("value", 0) or 0))
        ratio = val / max_val if max_val > 0 else 0
        anim = ease_out_cubic(min(1.0, max(0.0, (t - i * 0.09) / 0.45)))

        lbl = wrap_lines(draw, str(item.get("label", "")), f_lbl, label_col_w, max_lines=1)
        if lbl:
            draw.text((pad_x, ry + 14), lbl[0], font=f_lbl, fill=ink)
        det = str(item.get("detail", ""))
        if det:
            draw.text((pad_x, ry + 44), det[:28], font=f_det, fill=muted)

        bh = 36 if not vertical else 40
        by = ry + 18
        # Background track
        draw.rounded_rectangle([bar_x, by, bar_x + bar_max_w, by + bh], radius=10, fill=surface, outline=border, width=2)
        fill_w = int(bar_max_w * ratio * anim)
        if fill_w > 12:
            draw.rounded_rectangle([bar_x, by, bar_x + fill_w, by + bh], radius=10, fill=hex_to_rgb(colors[i % len(colors)]))

        num_text = f"{val * anim:.0f}" if val == int(val) else f"{val * anim:.1f}"
        draw.text((bar_x + bar_max_w + 18, by + 4), num_text, font=f_val, fill=ink)


def _render_chart_line(
    img: Image.Image,
    theme: dict[str, str],
    fig: dict[str, Any],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
) -> None:
    items = fig.get("items") or []
    if len(items) < 2:
        items = [{"x": 1, "y": 20}, {"x": 2, "y": 42}, {"x": 3, "y": 65}, {"x": 4, "y": 82}]

    xs = np.array([float(p.get("x", i)) for i, p in enumerate(items)], dtype=float)
    ys = np.array([float(p.get("y", 0)) for p in items], dtype=float)

    pad_x = int(w * 0.06)
    chart_w = w - pad_x * 2
    chart_h = max(220, content_bottom - content_top - 10)
    dpi = 100

    matplotlib_fig, ax = plt.subplots(figsize=(chart_w / dpi, chart_h / dpi), dpi=dpi)
    matplotlib_fig.patch.set_facecolor(theme["bg"])
    ax.set_facecolor(theme["surface"])

    # Interpolate smooth line progress
    p = ease_out_cubic(min(1.0, t * 1.15))
    dense_x = np.linspace(xs.min(), xs.max(), 180)
    dense_y = np.interp(dense_x, xs, ys)
    cutoff = max(2, int(len(dense_x) * p))

    ax.plot(dense_x[:cutoff], dense_y[:cutoff], color=theme["accent"], linewidth=4.0, solid_capstyle="round")
    ax.fill_between(dense_x[:cutoff], dense_y[:cutoff], ys.min() - (ys.max() - ys.min()) * 0.08, color=theme["accent"], alpha=0.18)

    # Reveal individual points as line reaches them
    x_limit = dense_x[cutoff - 1]
    for i, (xv, yv) in enumerate(zip(xs, ys)):
        if xv <= x_limit + 1e-6:
            ax.scatter([xv], [yv], color=theme["accent2"], edgecolor=theme["ink"], s=95, zorder=5, linewidth=2)
            lbl = str(items[i].get("label", "")).strip()
            if lbl:
                ax.annotate(
                    lbl,
                    (xv, yv),
                    textcoords="offset points",
                    xytext=(0, 14),
                    ha="center",
                    color=theme["ink"],
                    fontsize=12,
                    fontweight="bold",
                )

    y_pad = max(1.0, (ys.max() - ys.min()) * 0.22)
    ax.set_xlim(xs.min() - (xs.max() - xs.min()) * 0.06, xs.max() + (xs.max() - xs.min()) * 0.06)
    ax.set_ylim(ys.min() - y_pad * 0.6, ys.max() + y_pad)

    ax.set_xlabel(fig.get("x_label") or "", color=theme["muted"], fontsize=13, labelpad=8)
    ax.set_ylabel(fig.get("y_label") or "", color=theme["muted"], fontsize=13, labelpad=8)
    ax.tick_params(colors=theme["muted"], labelsize=11)
    ax.grid(True, linestyle="--", linewidth=0.9, color=theme["border"], alpha=0.75)
    for spine in ax.spines.values():
        spine.set_color(theme["border"])
        spine.set_linewidth(1.5)

    matplotlib_fig.tight_layout(pad=1.4)
    buf = io.BytesIO()
    matplotlib_fig.savefig(buf, format="png", facecolor=theme["bg"])
    plt.close(matplotlib_fig)
    buf.seek(0)
    chart_img = Image.open(buf).convert("RGB")
    img.paste(chart_img, (pad_x, content_top))


def _render_cycle_diagram(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    vertical: bool,
) -> None:
    items = items[:5] if items else [{"label": "Plan"}, {"label": "Build"}, {"label": "Test"}, {"label": "Refine"}]
    n = len(items)
    cx = w // 2
    area_h = max(240, content_bottom - content_top)
    cy = content_top + area_h // 2
    rx = int(w * (0.28 if not vertical else 0.31))
    ry = int(area_h * (0.35 if not vertical else 0.34))

    accent = hex_to_rgb(theme["accent"])
    accent2 = hex_to_rgb(theme["accent2"])
    surface = hex_to_rgb(theme["surface"])
    border = hex_to_rgb(theme["border"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])

    # Faint connecting ellipse
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=border, width=5)

    # Center badge
    draw.ellipse([cx - 56, cy - 56, cx + 56, cy + 56], fill=surface, outline=accent, width=3)
    f_mid = load_font(19, bold=True)
    mid_txt = "LOOP"
    mw = draw.textbbox((0, 0), mid_txt, font=f_mid)[2]
    draw.text((cx - mw // 2, cy - 12), mid_txt, font=f_mid, fill=accent)

    f_lbl = load_font(23 if not vertical else 24, bold=True)
    f_det = load_font(18 if not vertical else 19, bold=False)
    node_w = 248 if not vertical else 210
    node_h = 88 if not vertical else 96

    positions: list[tuple[int, int]] = []
    for i in range(n):
        ang = -math.pi / 2 + (2 * math.pi * i) / n
        positions.append((cx + int(rx * math.cos(ang)), cy + int(ry * math.sin(ang))))

    # Draw directional arrows along the ellipse between consecutive nodes
    for i in range(n):
        if t < (i + 0.35) / (n + 0.4):
            continue
        ang1 = -math.pi / 2 + (2 * math.pi * i) / n
        ang2 = -math.pi / 2 + (2 * math.pi * (i + 1)) / n
        mid = (ang1 + ang2) / 2.0
        tx = cx + int(rx * math.cos(mid))
        ty = cy + int(ry * math.sin(mid))
        dx = -rx * math.sin(mid)
        dy = ry * math.cos(mid)
        dlen = max(1.0, math.hypot(dx, dy))
        ux, uy = dx / dlen, dy / dlen
        _draw_arrow(draw, tx - ux * 20, ty - uy * 20, tx + ux * 20, ty + uy * 20, accent2, width=4, head_len=14)

    for i, item in enumerate(items):
        start_t = i / max(1, n + 0.4)
        local = ease_out_cubic((t - start_t) / 0.25)
        if local <= 0.02:
            continue
        px, py = positions[i]
        x0 = px - node_w // 2
        y0 = py - node_h // 2 + int((1 - local) * 18)
        is_current = t >= start_t and (t < (i + 1) / max(1, n + 0.1) or i == n - 1)
        draw.rounded_rectangle(
            [x0, y0, x0 + node_w, y0 + node_h],
            radius=14,
            fill=surface,
            outline=accent if is_current else accent2,
            width=4 if is_current else 2,
        )
        lbl = wrap_lines(draw, f"{i+1}. {item.get('label', '')}", f_lbl, node_w - 22, max_lines=1)
        if lbl:
            lw = draw.textbbox((0, 0), lbl[0], font=f_lbl)[2]
            draw.text((px - lw // 2, y0 + 16), lbl[0], font=f_lbl, fill=ink)
        det = wrap_lines(draw, str(item.get("detail", "")), f_det, node_w - 22, max_lines=1)
        if det:
            dw = draw.textbbox((0, 0), det[0], font=f_det)[2]
            draw.text((px - dw // 2, y0 + 50), det[0], font=f_det, fill=muted)


def _render_timeline(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    vertical: bool,
) -> None:
    items = items[:5] if items else [{"year": "01", "label": "Start", "detail": ""}]
    n = len(items)
    pad_x = int(w * 0.07)
    area_h = max(200, content_bottom - content_top)
    accent = hex_to_rgb(theme["accent"])
    accent2 = hex_to_rgb(theme["accent2"])
    surface = hex_to_rgb(theme["surface"])
    border = hex_to_rgb(theme["border"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])

    f_yr = load_font(20, bold=True)
    f_lbl = load_font(24, bold=True)
    f_det = load_font(19, bold=False)

    if not vertical:
        spine_y = content_top + area_h // 2
        x_start = pad_x + 40
        x_end = w - pad_x - 40
        anim_end = int(x_start + (x_end - x_start) * ease_out_cubic(min(1.0, t * 1.25)))
        draw.line([(x_start, spine_y), (x_end, spine_y)], fill=border, width=5)
        draw.line([(x_start, spine_y), (anim_end, spine_y)], fill=accent, width=6)

        step = (x_end - x_start) / max(1, n - 1) if n > 1 else 0
        card_w = min(230, int((w - pad_x * 2) / max(2, n) - 18))
        for i, item in enumerate(items):
            if t < i / max(1, n + 0.3):
                continue
            cx = int(x_start + i * step)
            above = (i % 2 == 0)
            draw.ellipse([cx - 12, spine_y - 12, cx + 12, spine_y + 12], fill=accent if above else accent2, outline=ink, width=2)
            cy0 = spine_y - 148 if above else spine_y + 28
            draw.line([(cx, spine_y + (-12 if above else 12)), (cx, cy0 + (120 if above else 0))], fill=border, width=2)
            cx0 = max(pad_x, min(w - pad_x - card_w, cx - card_w // 2))
            draw.rounded_rectangle([cx0, cy0, cx0 + card_w, cy0 + 120], radius=12, fill=surface, outline=border, width=2)
            draw.text((cx0 + 14, cy0 + 12), str(item.get("year", f"0{i+1}"))[:12], font=f_yr, fill=accent if above else accent2)
            lbl = wrap_lines(draw, str(item.get("label", "")), f_lbl, card_w - 28, max_lines=1)
            if lbl:
                draw.text((cx0 + 14, cy0 + 40), lbl[0], font=f_lbl, fill=ink)
            det = wrap_lines(draw, str(item.get("detail", "")), f_det, card_w - 28, max_lines=2)
            dy = cy0 + 72
            for ln in det:
                draw.text((cx0 + 14, dy), ln, font=f_det, fill=muted)
                dy += 22
    else:
        spine_x = pad_x + 28
        y0 = content_top + 28
        y1 = content_bottom - 28
        draw.line([(spine_x, y0), (spine_x, y1)], fill=border, width=5)
        draw.line([(spine_x, y0), (spine_x, int(y0 + (y1 - y0) * ease_out_cubic(t)))], fill=accent, width=6)
        step = (y1 - y0) / max(1, n)
        for i, item in enumerate(items):
            if t < i / max(1, n + 0.3):
                continue
            ny = int(y0 + i * step + step * 0.3)
            draw.ellipse([spine_x - 11, ny - 11, spine_x + 11, ny + 11], fill=accent, outline=ink, width=2)
            bx = spine_x + 34
            bw = w - pad_x - bx
            draw.rounded_rectangle([bx, ny - 36, bx + bw, ny + 62], radius=12, fill=surface, outline=border, width=2)
            draw.text((bx + 16, ny - 26), f"{item.get('year', '')}  {item.get('label', '')}"[:34], font=f_lbl, fill=ink)
            det = wrap_lines(draw, str(item.get("detail", "")), f_det, bw - 32, max_lines=2)
            dy = ny + 10
            for ln in det:
                draw.text((bx + 16, dy), ln, font=f_det, fill=muted)
                dy += 24


def _render_equation_steps(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    fig: dict[str, Any],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    vertical: bool,
) -> None:
    pad_x = int(w * 0.06)
    area_w = w - pad_x * 2
    accent = hex_to_rgb(theme["accent"])
    accent2 = hex_to_rgb(theme["accent2"])
    surface = hex_to_rgb(theme["surface"])
    border = hex_to_rgb(theme["border"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])

    formula = str(fig.get("formula") or "y = f(x)")
    f_eq = load_font(44 if not vertical else 38, mono=True)
    eq_h = 104
    draw.rounded_rectangle(
        [pad_x, content_top, w - pad_x, content_top + eq_h],
        radius=16,
        fill=surface,
        outline=accent,
        width=3,
    )
    fw = draw.textbbox((0, 0), formula, font=f_eq)[2]
    draw.text(((w - fw) // 2, content_top + 28), formula, font=f_eq, fill=ink)

    items = (fig.get("items") or [])[:4]
    y_cursor = content_top + eq_h + 26
    row_gap = 18
    f_sym = load_font(26, mono=True)
    f_det = load_font(23 if not vertical else 24, bold=False)

    avail = max(120, content_bottom - y_cursor)
    row_h = min(78, int((avail - row_gap * max(0, len(items) - 1)) / max(1, len(items))))
    for i, item in enumerate(items):
        start_t = 0.12 + i * 0.16
        local = ease_out_cubic((t - start_t) / 0.25)
        if local <= 0.02:
            continue
        ry = y_cursor + i * (row_h + row_gap) + int((1 - local) * 16)
        draw.rounded_rectangle([pad_x, ry, pad_x + area_w, ry + row_h], radius=12, fill=surface, outline=border, width=2)
        sym = str(item.get("label", ""))[:18]
        draw.text((pad_x + 24, ry + row_h // 2 - 14), sym, font=f_sym, fill=accent if i % 2 == 0 else accent2)
        sym_col = max(180, int(area_w * 0.28))
        det_lines = wrap_lines(draw, str(item.get("detail", "")), f_det, area_w - sym_col - 40, max_lines=2)
        dy = ry + (row_h // 2 - 14 if len(det_lines) == 1 else 14)
        for ln in det_lines:
            draw.text((pad_x + sym_col, dy), ln, font=f_det, fill=ink)
            dy += 28


def _render_hierarchy_tree(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
) -> None:
    if not items:
        items = [{"label": "Core Concept"}, {"label": "Part A"}, {"label": "Part B"}, {"label": "Part C"}]
    root = items[0]
    children = items[1:5]
    if not children:
        children = [{"label": "Detail"}]

    pad_x = int(w * 0.06)
    area_w = w - pad_x * 2
    area_h = max(200, content_bottom - content_top)
    accent = hex_to_rgb(theme["accent"])
    accent2 = hex_to_rgb(theme["accent2"])
    surface = hex_to_rgb(theme["surface"])
    border = hex_to_rgb(theme["border"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])

    f_lbl = load_font(25, bold=True)
    f_det = load_font(19, bold=False)

    root_w = min(400, int(area_w * 0.55))
    root_h = 92
    rx0 = (w - root_w) // 2
    ry0 = content_top + 16
    draw.rounded_rectangle([rx0, ry0, rx0 + root_w, ry0 + root_h], radius=14, fill=surface, outline=accent, width=4)
    rl = wrap_lines(draw, str(root.get("label", "")), f_lbl, root_w - 32, max_lines=1)
    if rl:
        lw = draw.textbbox((0, 0), rl[0], font=f_lbl)[2]
        draw.text((w // 2 - lw // 2, ry0 + 18), rl[0], font=f_lbl, fill=ink)
    rd = wrap_lines(draw, str(root.get("detail", "")), f_det, root_w - 32, max_lines=1)
    if rd:
        dw = draw.textbbox((0, 0), rd[0], font=f_det)[2]
        draw.text((w // 2 - dw // 2, ry0 + 54), rd[0], font=f_det, fill=muted)

    n = len(children)
    gap = 20
    cw = int((area_w - gap * (n - 1)) / n)
    ch = min(155, int(area_h * 0.45))
    cy0 = ry0 + root_h + 78
    mid_y = ry0 + root_h + 38

    draw.line([(w // 2, ry0 + root_h), (w // 2, mid_y)], fill=accent, width=4)

    for i, ch_item in enumerate(children):
        if t < (i + 0.4) / (n + 0.6):
            continue
        cx0 = pad_x + i * (cw + gap)
        cx_mid = cx0 + cw // 2
        draw.line([(w // 2, mid_y), (cx_mid, mid_y)], fill=accent2, width=3)
        draw.line([(cx_mid, mid_y), (cx_mid, cy0)], fill=accent2, width=3)
        draw.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + ch], radius=14, fill=surface, outline=border, width=2)
        cl = wrap_lines(draw, str(ch_item.get("label", "")), f_lbl, cw - 24, max_lines=2)
        ly = cy0 + 20
        for ln in cl:
            draw.text((cx0 + 14, ly), ln, font=f_lbl, fill=ink)
            ly += 30
        cd = wrap_lines(draw, str(ch_item.get("detail", "")), f_det, cw - 24, max_lines=2)
        for ln in cd:
            draw.text((cx0 + 14, ly + 8), ln, font=f_det, fill=muted)
            ly += 24


def _render_key_points(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    outro: bool = False,
) -> None:
    items = (items or [{"label": "Key Insight", "detail": "Break concepts into clear visual steps"}])[:4]
    n = len(items)
    pad_x = int(w * 0.06)
    area_w = w - pad_x * 2
    area_h = max(160, content_bottom - content_top)
    gap = 18
    row_h = min(98, int((area_h - gap * (n - 1)) / max(1, n)))

    accent = hex_to_rgb(theme["accent"])
    accent2 = hex_to_rgb(theme["accent2"])
    surface = hex_to_rgb(theme["surface"])
    border = hex_to_rgb(theme["border"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])
    bg = hex_to_rgb(theme["bg"])

    f_num = load_font(22, bold=True)
    f_lbl = load_font(26, bold=True)
    f_det = load_font(21, bold=False)

    y_start = content_top + (area_h - (n * row_h + (n - 1) * gap)) // 2
    for i, item in enumerate(items):
        start_t = i / max(1, n + 0.5)
        local = ease_out_cubic((t - start_t) / 0.28)
        if local <= 0.02:
            continue
        ry = y_start + i * (row_h + gap) + int((1 - local) * 18)
        col = accent if i % 2 == 0 else accent2
        draw.rounded_rectangle([pad_x, ry, pad_x + area_w, ry + row_h], radius=14, fill=surface, outline=border, width=2)
        badge_r = 22
        bx = pad_x + 38
        by = ry + row_h // 2
        draw.ellipse([bx - badge_r, by - badge_r, bx + badge_r, by + badge_r], fill=col)
        if outro:
            # Crisp vector checkmark (avoids missing glyph boxes in system fonts)
            draw.line(
                [(bx - 9, by + 1), (bx - 3, by + 8), (bx + 10, by - 7)],
                fill=bg,
                width=4,
                joint="curve",
            )
        else:
            mark = str(i + 1)
            mw = draw.textbbox((0, 0), mark, font=f_num)[2]
            draw.text((bx - mw // 2, by - 14), mark, font=f_num, fill=bg)

        tx = pad_x + 80
        lbl_lines = wrap_lines(draw, str(item.get("label", "")), f_lbl, area_w - 104, max_lines=2 if not item.get("detail") else 1)
        det_txt = str(item.get("detail", "")).strip()
        if det_txt:
            if lbl_lines:
                draw.text((tx, ry + 16), lbl_lines[0], font=f_lbl, fill=ink)
            det_lines = wrap_lines(draw, det_txt, f_det, area_w - 104, max_lines=1)
            if det_lines:
                draw.text((tx, ry + 52), det_lines[0], font=f_det, fill=muted)
        else:
            ly = ry + (row_h // 2 - (16 * len(lbl_lines)))
            for ln in lbl_lines:
                draw.text((tx, ly), ln, font=f_lbl, fill=ink)
                ly += 32


def _draw_caption_and_progress(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    w: int,
    h: int,
    caption_text: str,
    global_progress: float,
    vertical: bool,
) -> None:
    cap_h = 94 if not vertical else 150
    cap_y = h - cap_h
    draw.rectangle([0, cap_y, w, h], fill=hex_to_rgb(theme["caption_bg"]))

    if caption_text.strip():
        f_cap = load_font(25 if not vertical else 29, bold=False)
        max_cap_w = int(w * (0.80 if not vertical else 0.86))
        lines = wrap_lines(draw, caption_text, f_cap, max_cap_w, max_lines=2)
        line_h = 33 if not vertical else 39
        ty = cap_y + (cap_h - 8 - line_h * len(lines)) // 2
        for ln in lines:
            tw = draw.textbbox((0, 0), ln, font=f_cap)[2]
            draw.text(((w - tw) // 2, ty), ln, font=f_cap, fill=(246, 248, 250))
            ty += line_h

    # Subtle 4px global progress hairline along bottom edge
    bar_h = 4
    draw.rectangle([0, h - bar_h, w, h], fill=hex_to_rgb(theme["border"]))
    prog_w = int(w * max(0.0, min(1.0, global_progress)))
    draw.rectangle([0, h - bar_h, prog_w, h], fill=hex_to_rgb(theme["accent"]))


def _render_force_diagram(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    vertical: bool,
) -> None:
    """Physics free-body diagram with animated directional force arrows around a central mass."""
    items = (items or [
        {"label": "Gravity", "direction": "down", "magnitude": 85, "detail": "Pulls down"},
        {"label": "Momentum", "direction": "right", "magnitude": 80, "detail": "Carries forward"},
    ])[:4]
    cx = w // 2
    area_h = max(240, content_bottom - content_top)
    cy = content_top + area_h // 2

    accent = hex_to_rgb(theme["accent"])
    accent2 = hex_to_rgb(theme["accent2"])
    accent3 = hex_to_rgb(theme["accent3"])
    surface = hex_to_rgb(theme["surface"])
    border = hex_to_rgb(theme["border"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])
    colors = [accent3, accent, accent2, accent2]

    # Subtle reference axes
    axis_span_x = int(w * (0.36 if not vertical else 0.40))
    axis_span_y = int(area_h * 0.42)
    draw.line([(cx - axis_span_x, cy), (cx + axis_span_x, cy)], fill=border, width=2)
    draw.line([(cx, cy - axis_span_y), (cx, cy + axis_span_y)], fill=border, width=2)

    # Central mass block
    box_r = 46 if not vertical else 42
    draw.rounded_rectangle([cx - box_r, cy - box_r, cx + box_r, cy + box_r], radius=12, fill=surface, outline=ink, width=4)
    f_mass = load_font(20, bold=True)
    mt = "MASS"
    mw = draw.textbbox((0, 0), mt, font=f_mass)[2]
    draw.text((cx - mw // 2, cy - 12), mt, font=f_mass, fill=ink)

    f_lbl = load_font(22 if not vertical else 23, bold=True)
    f_det = load_font(18, bold=False)

    n = len(items)
    max_len_x = int(w * (0.20 if not vertical else 0.24))
    max_len_y = int(area_h * (0.28 if not vertical else 0.26))

    for i, item in enumerate(items):
        start_t = i / max(1, n + 0.5)
        local = ease_out_cubic((t - start_t) / 0.28)
        if local <= 0.02:
            continue
        direction = str(item.get("direction", "right")).lower()
        mag = max(25.0, min(100.0, float(item.get("magnitude", 75) or 75))) / 100.0
        col = colors[i % len(colors)]
        lbl = str(item.get("label", ""))[:22]
        det = str(item.get("detail", ""))[:30]

        if direction == "up":
            sx, sy = cx, cy - box_r - 4
            ex, ey = cx, sy - int((50 + max_len_y * mag) * local)
            tx, ty = cx + 18, ey - 8
        elif direction == "down":
            sx, sy = cx, cy + box_r + 4
            ex, ey = cx, sy + int((50 + max_len_y * mag) * local)
            tx, ty = cx + 18, ey - 32
        elif direction == "left":
            sx, sy = cx - box_r - 4, cy
            ex, ey = sx - int((56 + max_len_x * mag) * local), cy
            lw = draw.textbbox((0, 0), lbl, font=f_lbl)[2]
            if vertical:
                tx, ty = max(int(w * 0.05), (sx + ex) // 2 - lw // 2), cy - 68
            else:
                tx, ty = max(int(w * 0.04), ex - lw - 16), cy - 28
        else:
            sx, sy = cx + box_r + 4, cy
            ex, ey = sx + int((56 + max_len_x * mag) * local), cy
            if vertical:
                lw = draw.textbbox((0, 0), lbl, font=f_lbl)[2]
                tx, ty = min(w - int(w * 0.05) - lw - 40, (sx + ex) // 2 - lw // 2), cy - 68
            else:
                tx, ty = min(w - 220, ex + 16), cy - 28

        _draw_arrow(draw, sx, sy, ex, ey, col, width=8, head_len=20)
        draw.text((tx, ty), lbl, font=f_lbl, fill=col)
        if det:
            draw.text((tx, ty + 28), det, font=f_det, fill=muted)


def _render_trajectory_arc(
    img: Image.Image,
    theme: dict[str, str],
    fig: dict[str, Any],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
) -> None:
    """Matplotlib animated dual trajectory parabola comparing expected path vs actual fail."""
    curves = fig.get("items") or []
    if not curves or not isinstance(curves[0], dict) or "points" not in curves[0]:
        curves = [
            {"label": "Expected Path", "role": "expected", "points": [{"x": 0, "y": 0}, {"x": 3, "y": 3.5}, {"x": 6, "y": 0}]},
            {"label": "Actual Path", "role": "actual", "points": [{"x": 0, "y": 0}, {"x": 2, "y": 2.0}, {"x": 3.6, "y": 0}]},
        ]

    pad_x = int(w * 0.06)
    chart_w = w - pad_x * 2
    chart_h = max(230, content_bottom - content_top - 10)
    dpi = 100

    mf, ax = plt.subplots(figsize=(chart_w / dpi, chart_h / dpi), dpi=dpi)
    mf.patch.set_facecolor(theme["bg"])
    ax.set_facecolor(theme["surface"])

    all_x: list[float] = []
    all_y: list[float] = []
    p = ease_out_cubic(min(1.0, t * 1.15))

    for idx, curve in enumerate(curves[:2]):
        pts = curve.get("points") or []
        if len(pts) < 2:
            continue
        xs = np.array([float(pt.get("x", i)) for i, pt in enumerate(pts)], dtype=float)
        ys = np.array([float(pt.get("y", 0)) for pt in pts], dtype=float)
        all_x.extend(xs.tolist())
        all_y.extend(ys.tolist())

        # Smooth quadratic-interpolated curve
        dense_x = np.linspace(xs.min(), xs.max(), 160)
        deg = min(2, len(xs) - 1)
        poly = np.poly1d(np.polyfit(xs, ys, deg))
        dense_y = np.maximum(0.0, poly(dense_x))
        cutoff = max(2, int(len(dense_x) * p))

        is_actual = str(curve.get("role", "")).lower() == "actual" or idx == 1
        col = theme["accent3"] if is_actual else theme["accent2"]
        style = "-" if is_actual else "--"
        ax.plot(dense_x[:cutoff], dense_y[:cutoff], linestyle=style, color=col, linewidth=4.2, label=str(curve.get("label", "Path")))
        if cutoff >= len(dense_x) - 2:
            ax.scatter([xs[-1]], [ys[-1]], color=col, edgecolor=theme["ink"], s=110, zorder=6, linewidth=2)
            ax.annotate(
                "Impact" if is_actual else "Target",
                (xs[-1], ys[-1]),
                textcoords="offset points",
                xytext=(0, 14),
                ha="center",
                color=theme["ink"],
                fontsize=11,
                fontweight="bold",
            )

    if all_x and all_y:
        ax.set_xlim(min(all_x) - 0.3, max(all_x) + 0.6)
        ax.set_ylim(-0.25, max(all_y) * 1.32)

    ax.set_xlabel(fig.get("x_label") or "Distance", color=theme["muted"], fontsize=13, labelpad=8)
    ax.set_ylabel(fig.get("y_label") or "Height", color=theme["muted"], fontsize=13, labelpad=8)
    ax.tick_params(colors=theme["muted"], labelsize=11)
    ax.grid(True, linestyle="--", linewidth=0.9, color=theme["border"], alpha=0.75)
    leg = ax.legend(loc="upper right", facecolor=theme["bg"], edgecolor=theme["border"], fontsize=12)
    for txt in leg.get_texts():
        txt.set_color(theme["ink"])
    for spine in ax.spines.values():
        spine.set_color(theme["border"])
        spine.set_linewidth(1.5)

    mf.tight_layout(pad=1.4)
    buf = io.BytesIO()
    mf.savefig(buf, format="png", facecolor=theme["bg"])
    plt.close(mf)
    buf.seek(0)
    img.paste(Image.open(buf).convert("RGB"), (pad_x, content_top))


def _render_versus_split(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    vertical: bool,
) -> None:
    """High-contrast two-panel comparison: Wrong vs Right / Anime vs Real Physics / Myth vs Reality."""
    items = items[:2] if len(items) >= 2 else [
        {"label": "Expectation", "role": "wrong", "detail": "Feels simple at first"},
        {"label": "Physics Reality", "role": "right", "detail": "Forces take over fast"},
    ]
    pad_x = int(w * 0.06)
    area_w = w - pad_x * 2
    area_h = max(200, content_bottom - content_top)
    gap = 26

    surface = hex_to_rgb(theme["surface"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])
    wrong_col = hex_to_rgb(theme["accent3"])
    right_col = hex_to_rgb(theme["accent2"])

    f_lbl = load_font(29 if not vertical else 28, bold=True)
    f_pt = load_font(22 if not vertical else 23, bold=False)

    for i, item in enumerate(items):
        start_t = i * 0.34
        local = ease_out_cubic((t - start_t) / 0.3)
        if local <= 0.02:
            continue
        is_wrong = str(item.get("role", "")).lower() == "wrong" or (i == 0 and str(item.get("role", "")) != "right")
        col = wrong_col if is_wrong else right_col

        if not vertical:
            pw = (area_w - gap) // 2
            ph = min(330, area_h)
            x0 = pad_x + i * (pw + gap)
            y0 = content_top + (area_h - ph) // 2 + int((1 - local) * 20)
        else:
            pw = area_w
            ph = (area_h - gap) // 2
            x0 = pad_x
            y0 = content_top + i * (ph + gap) + int((1 - local) * 18)

        draw.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=16, fill=surface, outline=col, width=4)
        draw.rounded_rectangle([x0, y0, x0 + pw, y0 + 12], radius=4, fill=col)

        draw.text((x0 + 24, y0 + 28), str(item.get("label", ""))[:26], font=f_lbl, fill=col)
        raw_det = str(item.get("detail", ""))
        bullets = [b.strip() for b in raw_det.split(";") if b.strip()] or [raw_det]
        by = y0 + 82
        for b in bullets[:4]:
            draw.ellipse([x0 + 24, by + 9, x0 + 34, by + 19], fill=col)
            lines = wrap_lines(draw, b, f_pt, pw - 68, max_lines=2)
            for ln in lines:
                draw.text((x0 + 46, by), ln, font=f_pt, fill=ink)
                by += 30
            by += 14


def render_scene_frame(
    scene: dict[str, Any],
    scene_index: int,
    scene_total: int,
    width: int,
    height: int,
    theme_id: str,
    reveal_progress: float,
    global_progress: float,
    caption_text: str = "",
) -> Image.Image:
    theme = VISUAL_THEMES.get(theme_id, VISUAL_THEMES["slate_amber"])
    vertical = height > width
    img = Image.new("RGB", (width, height), color=hex_to_rgb(theme["bg"]))
    draw = ImageDraw.Draw(img)

    fig = scene.get("figure") or {}
    kind = str(fig.get("kind", "key_points")).lower()
    cap_reserve = 100 if not vertical else 156
    content_bottom = height - cap_reserve - (36 if fig.get("caption_note") else 12)

    if kind == "title_card":
        _render_title_card(img, draw, theme, fig, width, height - cap_reserve, reveal_progress, vertical)
    else:
        content_top = _draw_header(
            draw,
            theme,
            width,
            height,
            fig.get("heading") or scene.get("title", ""),
            fig.get("subtitle") or "",
            scene_index,
            scene_total,
            scene.get("title", ""),
            vertical,
            minimal_chrome=kind.startswith(("cutaway_", "animated_", "roblox_")),
        )
        items = fig.get("items") or []
        if kind == "flowchart":
            _render_flowchart(draw, theme, items, width, content_top, content_bottom, reveal_progress, vertical)
        elif kind == "comparison_bar":
            _render_comparison_bar(draw, theme, items, width, content_top, content_bottom, reveal_progress, vertical)
        elif kind == "chart_line":
            _render_chart_line(img, theme, fig, width, content_top, content_bottom, reveal_progress)
            draw = ImageDraw.Draw(img)
        elif kind == "cycle_diagram":
            _render_cycle_diagram(draw, theme, items, width, content_top, content_bottom, reveal_progress, vertical)
        elif kind == "timeline":
            _render_timeline(draw, theme, items, width, content_top, content_bottom, reveal_progress, vertical)
        elif kind == "equation_steps":
            _render_equation_steps(draw, theme, fig, width, content_top, content_bottom, reveal_progress, vertical)
        elif kind == "hierarchy_tree":
            _render_hierarchy_tree(draw, theme, items, width, content_top, content_bottom, reveal_progress)
        elif kind == "force_diagram":
            _render_force_diagram(draw, theme, items, width, content_top, content_bottom, reveal_progress, vertical)
        elif kind == "trajectory_arc":
            _render_trajectory_arc(img, theme, fig, width, content_top, content_bottom, reveal_progress)
            draw = ImageDraw.Draw(img)
        elif kind == "versus_split":
            _render_versus_split(draw, theme, items, width, content_top, content_bottom, reveal_progress, vertical)
        elif kind == "animated_swing_fail":
            render_animated_swing_fail(draw, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
        elif kind == "animated_tipping_fail":
            render_animated_tipping_fail(draw, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
        elif kind == "animated_impact_recoil":
            render_animated_impact_recoil(draw, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
        elif kind == "animated_chain_reaction":
            render_animated_chain_reaction(draw, theme, items, width, content_top, content_bottom, reveal_progress, load_font, vertical)
        elif kind == "cutaway_cross_section":
            img = render_cutaway_cross_section(img, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
            draw = ImageDraw.Draw(img)
        elif kind == "cutaway_slowmo_fracture":
            img = render_cutaway_slowmo_fracture(img, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
            draw = ImageDraw.Draw(img)
        elif kind == "cutaway_heart_pressure":
            img = render_cutaway_heart_pressure(img, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
            draw = ImageDraw.Draw(img)
        elif kind == "cutaway_camera_dive":
            img = render_cutaway_camera_dive(img, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
            draw = ImageDraw.Draw(img)
        elif kind == "roblox_obby_jump":
            img = render_roblox_obby_jump(img, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
            draw = ImageDraw.Draw(img)
        elif kind == "roblox_speed_ramp":
            img = render_roblox_speed_ramp(img, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
            draw = ImageDraw.Draw(img)
        elif kind == "roblox_physics_fail":
            img = render_roblox_physics_fail(img, theme, width, content_top, content_bottom, reveal_progress, load_font, vertical)
            draw = ImageDraw.Draw(img)
        elif kind == "roblox_real_world_sim":
            img = render_roblox_real_world_sim(img, theme, items, width, content_top, content_bottom, reveal_progress, load_font, vertical)
            draw = ImageDraw.Draw(img)
        elif kind == "outro_card":
            _render_key_points(draw, theme, items, width, content_top, content_bottom, reveal_progress, outro=True)
        else:
            _render_key_points(draw, theme, items, width, content_top, content_bottom, reveal_progress, outro=False)

        _draw_footer_note(draw, theme, width, height - cap_reserve - 32, str(fig.get("caption_note", "")))

    _draw_caption_and_progress(draw, theme, width, height, caption_text, global_progress, vertical)
    return img


def render_thumbnail(
    title: str,
    subtitle: str,
    category: str,
    theme_id: str,
    out_path: Path,
) -> Path:
    theme = VISUAL_THEMES.get(theme_id, VISUAL_THEMES["slate_amber"])
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), color=hex_to_rgb(theme["bg"]))
    draw = ImageDraw.Draw(img)
    accent = hex_to_rgb(theme["accent"])
    accent2 = hex_to_rgb(theme["accent2"])
    ink = hex_to_rgb(theme["ink"])
    muted = hex_to_rgb(theme["muted"])
    border = hex_to_rgb(theme["border"])

    # Geometric motif on right
    cx, cy = 1020, 360
    for r, col, lw in [(210, border, 4), (150, accent2, 6), (92, accent, 8)]:
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=lw)
    draw.ellipse([cx - 24, cy - 24, cx + 24, cy + 24], fill=ink)

    draw.rectangle([72, 118, 174, 128], fill=accent)
    f_cat = load_font(26, bold=True)
    draw.text((72, 148), category.upper()[:24], font=f_cat, fill=accent2)

    f_title = load_font(68, bold=True)
    y = 205
    for ln in wrap_lines(draw, title, f_title, 760, max_lines=3):
        draw.text((72, y), ln, font=f_title, fill=ink)
        y += 78

    if subtitle:
        f_sub = load_font(28, bold=False)
        for ln in wrap_lines(draw, subtitle, f_sub, 720, max_lines=2):
            draw.text((72, y + 16), ln, font=f_sub, fill=muted)
            y += 38

    draw.rectangle([0, h - 10, w, h], fill=accent)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    return out_path
