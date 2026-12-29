"""Cinematic Cutaway Lab 24fps cross-section & physics animation scenes.

Visual upgrades over flat stick-figure diagrams:
- 3D-lit layered capsule geometry (shadow side, midtone, bright rim highlight)
- Subtle radial studio vignette + soft stress bloom glow
- Micro camera shake decaying cleanly on impact/snap moments
- Cross-section cutaways, branching stress cracks, pulsing ECG/pressure chambers,
  and multi-layer macro-to-micro zoom dives
- Crisp leader-line callouts locked to moving parts
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from backend.motion_curves import ease_enter, ease_move, ease_pop, follow_through_t, window


_VIGNETTE_CACHE: dict[tuple[int, int], np.ndarray] = {}


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _ease_out(t: float) -> float:
    return ease_enter(t)


def _ease_in_out(t: float) -> float:
    return ease_move(t)


def _mix(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = _clamp(t)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _get_vignette_mask(w: int, h: int) -> np.ndarray:
    key = (w, h)
    if key in _VIGNETTE_CACHE:
        return _VIGNETTE_CACHE[key]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.56)
    ny = (yy - h * 0.48) / (h * 0.62)
    dist = np.sqrt(nx * nx + ny * ny)
    # Keeps center 100% crisp, darkens outer studio corners smoothly to ~0.62x
    mask = np.clip(1.0 - 0.36 * np.clip(dist - 0.35, 0.0, 1.3) ** 1.4, 0.58, 1.0)
    mask3 = mask[:, :, None]
    _VIGNETTE_CACHE[key] = mask3
    return mask3


def _apply_cinema_pass(
    base_img: Image.Image,
    glow_layer: Image.Image | None,
    shake_dx: int = 0,
    shake_dy: int = 0,
) -> Image.Image:
    """Composite soft emissive glow + subtle radial studio vignette + optional impact camera shake."""
    w, h = base_img.size
    out = base_img
    if glow_layer is not None:
        bloom = glow_layer.filter(ImageFilter.GaussianBlur(radius=14))
        arr = np.asarray(out, dtype=np.float32)
        garr = np.asarray(bloom, dtype=np.float32)
        arr = np.clip(arr + garr * 0.92, 0.0, 255.0)
        arr *= _get_vignette_mask(w, h)
        out = Image.fromarray(arr.astype(np.uint8), mode="RGB")
    else:
        arr = np.asarray(out, dtype=np.float32) * _get_vignette_mask(w, h)
        out = Image.fromarray(arr.astype(np.uint8), mode="RGB")

    if shake_dx or shake_dy:
        shifted = Image.new("RGB", (w, h), (10, 14, 19))
        shifted.paste(out, (shake_dx, shake_dy))
        out = shifted
    return out


def _draw_callout(
    draw: ImageDraw.ImageDraw,
    anchor: tuple[float, float],
    elbow: tuple[float, float],
    label: str,
    detail: str,
    color: tuple[int, int, int],
    ink: tuple[int, int, int],
    muted: tuple[int, int, int],
    load_font_fn: Any,
    align_right: bool = False,
    reveal: float = 1.0,
) -> None:
    if reveal <= 0.02:
        return
    ax, ay = anchor
    ex, ey = elbow
    # Overshoot pop on anchor dot (Secondary layer follow-through)
    dot_r = max(2.0, 6.0 * ease_pop(min(1.0, reveal * 1.6)))
    draw.ellipse([ax - dot_r, ay - dot_r, ax + dot_r, ay + dot_r], fill=color)
    draw.ellipse([ax - 11, ay - 11, ax + 11, ay + 11], outline=color, width=2)
    f_l = load_font_fn(19, bold=True)
    f_d = load_font_fn(15, bold=False)
    tw = max(
        draw.textbbox((0, 0), label, font=f_l)[2],
        draw.textbbox((0, 0), detail, font=f_d)[2] if detail else 0,
    )
    end_x = ex - tw - 12 if align_right else ex + tw + 12

    # Progressive draw-on leader line from anchor -> elbow -> horizontal underline
    p1 = _clamp(reveal * 2.0)
    p2 = _clamp((reveal - 0.35) * 2.0)
    cur_ex = ax + (ex - ax) * p1
    cur_ey = ay + (ey - ay) * p1
    draw.line([(ax, ay), (cur_ex, cur_ey)], fill=color, width=2)
    if p2 > 0.02:
        cur_end_x = ex + (end_x - ex) * p2
        draw.line([(ex, ey), (cur_end_x, ey)], fill=color, width=2)
    if reveal > 0.45:
        tx = ex - tw - 6 if align_right else ex + 8
        draw.text((tx, ey - 26), label, font=f_l, fill=color)
        if detail:
            draw.text((tx, ey + 5), detail, font=f_d, fill=muted)


def _draw_hud_badge(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    w: int,
    top_y: int,
    left_label: str,
    right_value: str,
    load_font_fn: Any,
    accent_color: tuple[int, int, int] | None = None,
) -> None:
    f = load_font_fn(17, bold=True)
    dot_col = accent_color or _rgb(theme["accent3"])
    surface = _rgb(theme["surface"])
    border = _rgb(theme["border"])
    ink = _rgb(theme["ink"])
    txt = f"{left_label}   {right_value}"
    tw = draw.textbbox((0, 0), txt, font=f)[2] + 42
    x1 = int(w * 0.94)
    x0 = x1 - tw
    draw.rounded_rectangle([x0, top_y, x1, top_y + 34], radius=7, fill=surface, outline=border, width=2)
    draw.ellipse([x0 + 12, top_y + 12, x0 + 22, top_y + 22], fill=dot_col)
    draw.text((x0 + 30, top_y + 7), txt, font=f, fill=ink)


def _draw_3d_capsule_segment(
    draw: ImageDraw.ImageDraw,
    p1: tuple[float, float],
    p2: tuple[float, float],
    radius: float,
    base_col: tuple[int, int, int],
    rim_col: tuple[int, int, int],
    shadow_col: tuple[int, int, int],
) -> None:
    """Painterly 3D-lit rounded capsule using layered shadow, body, and top rim strokes."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    length = max(1.0, math.hypot(dx, dy))
    nx, ny = -dy / length, dx / length  # perpendicular normal

    w_full = max(4, int(radius * 2))
    # Back shadow layer
    draw.line([(x1 + nx * 2, y1 + ny * 2), (x2 + nx * 2, y2 + ny * 2)], fill=shadow_col, width=w_full)
    draw.ellipse([x1 - radius, y1 - radius, x1 + radius, y1 + radius], fill=shadow_col)
    draw.ellipse([x2 - radius, y2 - radius, x2 + radius, y2 + radius], fill=shadow_col)

    # Core midtone
    w_mid = max(3, int(radius * 1.65))
    draw.line([(x1, y1), (x2, y2)], fill=base_col, width=w_mid)
    r_mid = radius * 0.82
    draw.ellipse([x1 - r_mid, y1 - r_mid, x1 + r_mid, y1 + r_mid], fill=base_col)
    draw.ellipse([x2 - r_mid, y2 - r_mid, x2 + r_mid, y2 + r_mid], fill=base_col)

    # Bright studio key-light rim on one edge
    off = radius * 0.36
    draw.line([(x1 - nx * off, y1 - ny * off), (x2 - nx * off, y2 - ny * off)], fill=rim_col, width=max(2, int(radius * 0.42)))


def render_cutaway_cross_section(
    base_img: Image.Image,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = False,
) -> Image.Image:
    """Layered 3D-shaded cutaway cross-section (Outer Shield -> Absorber Layer -> Inner Core).
    External pressure drives inward, internal stress waves bloom amber-coral, and peak snap triggers shake!
    """
    draw = ImageDraw.Draw(base_img)
    glow = Image.new("RGB", (w, base_img.size[1]), (0, 0, 0))
    gdraw = ImageDraw.Draw(glow)

    ink = _rgb(theme["ink"])
    muted = _rgb(theme["muted"])
    accent = _rgb(theme["accent"])
    teal = _rgb(theme["accent2"])
    coral = _rgb(theme["accent3"])
    surface = _rgb(theme["surface"])
    border = _rgb(theme["border"])

    cx = w // 2
    area_h = max(240, content_bottom - content_top)
    cy = content_top + area_h // 2 + 10

    _draw_hud_badge(draw, theme, w, content_top + 4, "CUTAWAY", f"{t * 2.2:.2f}s", load_font_fn, accent_color=coral if t > 0.6 else teal)

    # Compression ramps smoothly, hits peak snap at 0.72, slightly rebounds
    if t < 0.72:
        stress = _ease_in_out(t / 0.72)
    else:
        stress = 1.0 - 0.16 * _ease_out((t - 0.72) / 0.28)

    slab_w = int(w * (0.58 if not vertical else 0.76))
    slab_h = int(min(area_h * 0.62, 235 if not vertical else 290))
    dent = int(34 * stress)

    # Outer 3D pedestal shadow ellipse
    draw.ellipse([cx - slab_w * 0.52, cy + slab_h * 0.48, cx + slab_w * 0.52, cy + slab_h * 0.62], fill=(8, 11, 15))

    # Draw 3 distinct cross-section strata as curved bands bending inward under load
    layers = [
        ("OUTER SHELL", 0.0, 0.28, (54, 69, 86), (94, 118, 144)),
        ("TISSUE / CUSHION", 0.28, 0.68, _mix((44, 102, 98), (156, 72, 46), stress), _mix(teal, accent, stress)),
        ("INNER CORE", 0.68, 1.0, _mix((196, 206, 218), (242, 198, 168), stress * 0.6), ink),
    ]

    segs = 28
    x0 = cx - slab_w // 2
    y_top_base = cy - slab_h // 2

    for _, f0, f1, fill_c, rim_c in layers:
        top_pts = []
        bot_pts = []
        for s in range(segs + 1):
            u = s / segs
            px = x0 + u * slab_w
            bell = math.exp(-((u - 0.5) * 4.2) ** 2)
            dy_top = dent * bell * (1.0 - f0 * 0.55)
            dy_bot = dent * bell * (1.0 - f1 * 0.55)
            top_pts.append((px, y_top_base + slab_h * f0 + dy_top))
            bot_pts.append((px, y_top_base + slab_h * f1 + dy_bot))
        poly = top_pts + list(reversed(bot_pts))
        draw.polygon(poly, fill=fill_c, outline=border)
        draw.line(top_pts, fill=rim_c, width=3)

    # Emissive stress hotspot right inside the cushion core
    hot_r = int(22 + 54 * stress)
    hot_col = _mix(accent, coral, stress)
    hx, hy = cx, int(y_top_base + slab_h * 0.52 + dent * 0.72)
    gdraw.ellipse([hx - hot_r, hy - hot_r // 2, hx + hot_r, hy + hot_r // 2], fill=hot_col)
    if stress > 0.35:
        for ring in (0.65, 1.05):
            rr = int(hot_r * ring)
            draw.ellipse([hx - rr, hy - rr // 2, hx + rr, hy + rr // 2], outline=hot_col, width=2)

    # Heavy animated plunger/load cylinder pressing down from top
    plunger_w = int(slab_w * 0.20)
    plunger_bot = y_top_base + dent - 2
    plunger_top = content_top + 16
    _draw_3d_capsule_segment(
        draw,
        (cx, plunger_top + 18),
        (cx, plunger_bot - 14),
        radius=plunger_w * 0.32,
        base_col=(72, 84, 98),
        rim_col=ink,
        shadow_col=(28, 35, 44),
    )
    # Downward force arrow
    f_lbl = load_font_fn(17, bold=True)
    draw.text((cx + int(plunger_w * 0.42), plunger_top + 28), f"LOAD {int(stress * 100)}%", font=f_lbl, fill=hot_col)

    # Micro crack flash right at peak stress (t >= 0.70)
    if t >= 0.70:
        cu = _ease_out((t - 0.70) / 0.18)
        cracks = [
            [(hx, hy - 8), (hx - 22 * cu, hy + 18 * cu), (hx - 48 * cu, hy + 38 * cu)],
            [(hx, hy - 4), (hx + 18 * cu, hy + 22 * cu), (hx + 44 * cu, hy + 42 * cu)],
            [(hx, hy), (hx - 8 * cu, hy + 34 * cu)],
        ]
        for path in cracks:
            draw.line(path, fill=(255, 240, 210), width=3)
            gdraw.line(path, fill=coral, width=6)

    # Crisp staggered draw-on leader callouts (follow-through rhythm from animated-infographic)
    if not vertical:
        _draw_callout(
            draw,
            (x0 + slab_w * 0.18, y_top_base + slab_h * 0.14),
            (x0 - 24, y_top_base + 18),
            "OUTER LAYER",
            "Bends inward first",
            teal, ink, muted, load_font_fn, align_right=True,
            reveal=follow_through_t(t, 0.04, lag=0.02, duration=0.30),
        )
        _draw_callout(
            draw,
            (x0 + slab_w * 0.82, y_top_base + slab_h * 0.50),
            (x0 + slab_w + 26, y_top_base + slab_h * 0.48),
            "ABSORBER CORE",
            "Compresses & heats",
            hot_col, ink, muted, load_font_fn, align_right=False,
            reveal=follow_through_t(t, 0.22, lag=0.04, duration=0.30),
        )
        _draw_callout(
            draw,
            (x0 + slab_w * 0.78, y_top_base + slab_h * 0.86),
            (x0 + slab_w + 26, y_top_base + slab_h * 0.90),
            "STRUCTURAL BASE",
            "Snaps past threshold",
            ink, ink, muted, load_font_fn, align_right=False,
            reveal=follow_through_t(t, 0.42, lag=0.04, duration=0.30),
        )

    # Subtle decaying camera shake at exact fracture moment
    sdx = sdy = 0
    if 0.70 <= t <= 0.82:
        decay = 1.0 - (t - 0.70) / 0.12
        sdx = int(math.sin(t * 220) * 9 * decay)
        sdy = int(math.cos(t * 190) * 6 * decay)

    return _apply_cinema_pass(base_img, glow, sdx, sdy)


def render_cutaway_slowmo_fracture(
    base_img: Image.Image,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = False,
) -> Image.Image:
    """3D-shaded beam/bone bending under load -> heatmap glow -> branching crack -> sudden snap + debris."""
    draw = ImageDraw.Draw(base_img)
    glow = Image.new("RGB", (w, base_img.size[1]), (0, 0, 0))
    gdraw = ImageDraw.Draw(glow)

    ink = _rgb(theme["ink"])
    muted = _rgb(theme["muted"])
    accent = _rgb(theme["accent"])
    teal = _rgb(theme["accent2"])
    coral = _rgb(theme["accent3"])
    surface = _rgb(theme["surface"])
    border = _rgb(theme["border"])

    cx = w // 2
    area_h = max(240, content_bottom - content_top)
    mid_y = content_top + area_h // 2
    snap_t = 0.68

    _draw_hud_badge(draw, theme, w, content_top + 4, "SLOW-MO", f"STRESS {int(min(1.0, t / snap_t) * 100)}%", load_font_fn, accent_color=coral if t >= 0.5 else accent)

    beam_half = int(w * (0.34 if not vertical else 0.39))
    rad = 24 if not vertical else 20

    # End clamp supports
    for side in (-1, 1):
        sx = cx + side * beam_half
        draw.rounded_rectangle([sx - 18, mid_y + 18, sx + 18, mid_y + 72], radius=6, fill=surface, outline=border, width=3)

    if t < snap_t:
        u = _ease_in_out(t / snap_t)
        sag = 78 * u
        segs = 32
        pts = []
        for s in range(segs + 1):
            f = (s / segs) * 2.0 - 1.0
            px = cx + f * beam_half
            py = mid_y + sag * (1.0 - f * f)
            pts.append((px, py))

        # Smooth continuous 3D-lit beam (no segmented joint rings!)
        draw.line([(p[0], p[1] + 5) for p in pts], fill=(58, 66, 76), width=int(rad * 2.08), joint="curve")
        draw.line(pts, fill=(192, 200, 210), width=int(rad * 1.72), joint="curve")
        for i in range(segs):
            center_weight = 1.0 - abs((i / segs) * 2.0 - 1.0)
            heat = _clamp(u * (center_weight ** 1.45) * 1.35)
            if heat > 0.12:
                col = _mix((192, 200, 210), coral, heat)
                draw.line([pts[i], pts[i + 1]], fill=col, width=int(rad * 1.68), joint="curve")
                gdraw.line([pts[i], pts[i + 1]], fill=_mix(accent, coral, heat), width=int(rad * 1.35))
        # Continuous top rim highlight
        draw.line([(p[0], p[1] - rad * 0.42) for p in pts], fill=(248, 250, 252), width=max(3, int(rad * 0.28)), joint="curve")

        # Top downward load indicator
        load_y = mid_y + sag - rad - 10
        draw.line([(cx, content_top + 38), (cx, load_y - 16)], fill=coral, width=7)
        draw.polygon([(cx, load_y), (cx - 15, load_y - 22), (cx + 15, load_y - 22)], fill=coral)

        # Hairline crack warning starts at 0.42
        if t > 0.42:
            cu = (t - 0.42) / (snap_t - 0.42)
            cy_mid = mid_y + sag
            draw.line([(cx, cy_mid - rad), (cx - 8 * cu, cy_mid - rad + 26 * cu), (cx + 6 * cu, cy_mid - rad + 42 * cu)], fill=(255, 235, 195), width=3)

        sdx = sdy = 0
    else:
        u = _ease_out((t - snap_t) / (1.0 - snap_t))
        drop = 38 * u
        tilt = math.radians(24 * u)

        # Left snapped half & right snapped half rotating apart!
        lx0, ly0 = cx - beam_half, mid_y
        lx1, ly1 = cx - 18 - 18 * u, mid_y + 72 + drop
        _draw_3d_capsule_segment(draw, (lx0, ly0), (lx1, ly1), rad, (186, 194, 204), ink, (64, 72, 82))

        rx0, ry0 = cx + 18 + 18 * u, mid_y + 72 + drop
        rx1, ry1 = cx + beam_half, mid_y
        _draw_3d_capsule_segment(draw, (rx0, ry0), (rx1, ry1), rad, (186, 194, 204), ink, (64, 72, 82))

        # Explosive flash + flying debris shards
        fx, fy = cx, mid_y + 74
        fr = int(20 + 115 * u)
        draw.ellipse([fx - fr, fy - fr, fx + fr, fy + fr], outline=coral, width=4)
        gdraw.ellipse([fx - fr // 2, fy - fr // 2, fx + fr // 2, fy + fr // 2], fill=_mix(coral, accent, u))

        for k in range(12):
            ang = -math.pi + (2 * math.pi * k) / 12 + 0.25
            dist = (28 + (k % 3) * 32) + 145 * u
            px = fx + math.cos(ang) * dist
            py = fy + math.sin(ang) * dist + 42 * u * u
            r_pt = max(3, int(7 * (1.0 - u * 0.55)))
            col = accent if k % 2 == 0 else (255, 224, 170)
            draw.polygon([(px, py - r_pt), (px + r_pt, py), (px, py + r_pt), (px - r_pt, py)], fill=col)

        f_snap = load_font_fn(34, bold=True)
        sw = draw.textbbox((0, 0), "SNAP!", font=f_snap)[2]
        draw.text((cx - sw // 2, content_top + 48), "SNAP!", font=f_snap, fill=coral)

        decay = max(0.0, 1.0 - (t - snap_t) / 0.14)
        sdx = int(math.sin(t * 250) * 12 * decay)
        sdy = int(math.cos(t * 210) * 9 * decay)

    # Bottom tension progress bar
    bx0, bx1 = int(w * 0.12), int(w * 0.88)
    by = content_bottom - 24
    load_ratio = min(1.0, t / snap_t)
    draw.rounded_rectangle([bx0, by, bx1, by + 16], radius=8, fill=surface, outline=border, width=2)
    fill_w = int((bx1 - bx0 - 6) * load_ratio)
    if fill_w > 6:
        draw.rounded_rectangle([bx0 + 3, by + 3, bx0 + 3 + fill_w, by + 13], radius=6, fill=_mix(teal, coral, load_ratio))
    draw.text((bx0, by - 24), "CRITICAL LIMIT", font=load_font_fn(14, bold=True), fill=muted)

    return _apply_cinema_pass(base_img, glow, sdx, sdy)


def render_cutaway_heart_pressure(
    base_img: Image.Image,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = False,
) -> Image.Image:
    """Pulsing stylized pressure chamber / heart cutaway with accelerating fluid particles and live ECG."""
    draw = ImageDraw.Draw(base_img)
    glow = Image.new("RGB", (w, base_img.size[1]), (0, 0, 0))
    gdraw = ImageDraw.Draw(glow)

    ink = _rgb(theme["ink"])
    muted = _rgb(theme["muted"])
    accent = _rgb(theme["accent"])
    teal = _rgb(theme["accent2"])
    coral = _rgb(theme["accent3"])
    surface = _rgb(theme["surface"])
    border = _rgb(theme["border"])

    bpm = int(72 + 115 * _ease_in_out(t))
    phase = t * (4.0 + 7.5 * t)
    pulse = max(0.0, math.sin(phase * math.pi)) ** 4

    _draw_hud_badge(draw, theme, w, content_top + 4, "RATE", f"{bpm} BPM", load_font_fn, accent_color=coral if bpm > 130 else teal)

    cx = w // 2
    area_h = max(240, content_bottom - content_top)
    cy = content_top + int(area_h * 0.42)
    base_r = int(min(w * 0.19, area_h * 0.25))
    r = int(base_r * (1.0 + 0.16 * pulse))
    chamber_col = _mix(teal, coral, t)

    # Vessel pipes left & right
    pipe_w = int(base_r * 0.48)
    _draw_3d_capsule_segment(draw, (int(w * 0.08), cy), (cx - r + 10, cy), pipe_w * 0.45, (42, 54, 68), border, (14, 19, 25))
    _draw_3d_capsule_segment(draw, (cx + r - 10, cy), (int(w * 0.92), cy), pipe_w * 0.45, (42, 54, 68), border, (14, 19, 25))

    # Moving pressure particles rushing through the vessels & chamber
    n_pts = 18
    speed = 1.0 + 2.8 * t
    span = w * 0.84
    for i in range(n_pts):
        u = (i / n_pts + t * speed * 0.6) % 1.0
        px = int(w * 0.08 + u * span)
        py = cy + int(math.sin(u * 16 + i) * (pipe_w * 0.22))
        pr = 7 if abs(px - cx) < r else 5
        pcol = _mix(accent, coral, t)
        draw.ellipse([px - pr, py - pr, px + pr, py + pr], fill=pcol)
        gdraw.ellipse([px - pr - 3, py - pr - 3, px + pr + 3, py + pr + 3], fill=pcol)

    # Chamber outer shell + pulsing glow
    draw.ellipse([cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10], fill=(22, 28, 36), outline=chamber_col, width=5)
    inner_r = int(r * 0.72)
    draw.ellipse([cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r], fill=_mix((28, 42, 46), (112, 34, 30), t))
    if pulse > 0.2:
        gdraw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=chamber_col, width=10)

    f_val = load_font_fn(28, bold=True)
    ptxt = f"{int(100 + 85 * t)}%"
    pw = draw.textbbox((0, 0), ptxt, font=f_val)[2]
    draw.text((cx - pw // 2, cy - 16), ptxt, font=f_val, fill=ink)
    draw.text((cx - 40, cy + 16), "PRESSURE", font=load_font_fn(12, bold=True), fill=muted)

    # Rolling ECG strip at bottom of scene
    ex0, ex1 = int(w * 0.08), int(w * 0.92)
    ey_mid = content_bottom - 44
    draw.rounded_rectangle([ex0, ey_mid - 34, ex1, ey_mid + 34], radius=10, fill=surface, outline=border, width=2)
    ecg_pts = []
    steps = 120
    for s in range(steps + 1):
        u = s / steps
        px = ex0 + 10 + u * (ex1 - ex0 - 20)
        cyc = (u * (3.0 + 4.0 * t) - t * 2.2) % 1.0
        amp = 0.0
        if 0.45 < cyc < 0.50:
            amp = -24.0
        elif 0.50 <= cyc < 0.55:
            amp = 18.0
        elif 0.55 <= cyc < 0.62:
            amp = -7.0
        ecg_pts.append((px, ey_mid + amp * (0.7 + 0.4 * t)))
    draw.line(ecg_pts, fill=chamber_col, width=3)
    gdraw.line(ecg_pts, fill=chamber_col, width=4)

    return _apply_cinema_pass(base_img, glow)


def render_cutaway_camera_dive(
    base_img: Image.Image,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = False,
) -> Image.Image:
    """Dramatic macro-to-micro camera zoom dive (1x -> 10x -> 100x) with concentric layers and rushing atoms."""
    draw = ImageDraw.Draw(base_img)
    glow = Image.new("RGB", (w, base_img.size[1]), (0, 0, 0))
    gdraw = ImageDraw.Draw(glow)

    ink = _rgb(theme["ink"])
    muted = _rgb(theme["muted"])
    accent = _rgb(theme["accent"])
    teal = _rgb(theme["accent2"])
    coral = _rgb(theme["accent3"])

    cx = w // 2
    area_h = max(240, content_bottom - content_top)
    cy = content_top + area_h // 2

    zoom_x = int(1 + 99 * (t ** 2.2))
    _draw_hud_badge(draw, theme, w, content_top + 4, "ZOOM", f"{zoom_x}x", load_font_fn, accent_color=accent)

    # Expanding nested cutaway rings clipped to stage box so header text stays untouched
    stage_bg = _rgb(theme["bg"])
    base_layer = Image.new("RGB", base_img.size, stage_bg)
    bdraw = ImageDraw.Draw(base_layer)
    base_scale = 0.6 + 6.5 * (t ** 2.0)
    ring_defs = [
        (0.08, teal, "MACRO SURFACE"),
        (0.18, accent, "FIBER MATRIX"),
        (0.34, coral, "CELLULAR CORE"),
        (0.62, ink, "ATOMIC LATTICE"),
    ]
    for factor, col, lbl in ring_defs:
        rr = base_scale * min(w, area_h) * factor
        if 20 < rr < max(w, area_h) * 0.95:
            bdraw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=4)
            gdraw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=3)

    for k in range(22):
        ang = (2 * math.pi * k) / 22 + t * 0.8
        u = ((t * 1.9 + k * 0.13) % 1.0)
        dist = 18 + u * max(w, area_h) * 0.50
        px = cx + math.cos(ang) * dist
        py = cy + math.sin(ang) * dist
        pr = 2 + int(8 * u)
        col = accent if k % 3 == 0 else (teal if k % 3 == 1 else coral)
        bdraw.ellipse([px - pr, py - pr, px + pr, py + pr], fill=col)

    # Paste ONLY the clipped stage region onto base_img so the header text stays untouched
    crop_box = (0, content_top, w, content_bottom)
    base_img.paste(base_layer.crop(crop_box), crop_box)
    gdraw.rectangle([0, 0, w, content_top], fill=(0, 0, 0))
    gdraw.rectangle([0, content_bottom, w, base_img.size[1]], fill=(0, 0, 0))
    draw = ImageDraw.Draw(base_img)
    _draw_hud_badge(draw, theme, w, content_top + 4, "ZOOM", f"{zoom_x}x", load_font_fn, accent_color=accent)

    # Center camera focus reticle
    ret = 36
    draw.arc([cx - ret, cy - ret, cx + ret, cy + ret], start=10, end=80, fill=ink, width=3)
    draw.arc([cx - ret, cy - ret, cx + ret, cy + ret], start=100, end=170, fill=ink, width=3)
    draw.arc([cx - ret, cy - ret, cx + ret, cy + ret], start=190, end=260, fill=ink, width=3)
    draw.arc([cx - ret, cy - ret, cx + ret, cy + ret], start=280, end=350, fill=ink, width=3)

    # Current layer label centered cleanly below reticle
    stage = "MACRO SURFACE" if t < 0.28 else ("FIBER MATRIX" if t < 0.55 else ("CELLULAR CORE" if t < 0.80 else "MICROSCOPIC SNAP"))
    f_st = load_font_fn(22, bold=True)
    sw = draw.textbbox((0, 0), stage, font=f_st)[2]
    draw.text((cx - sw // 2, cy + ret + 18), stage, font=f_st, fill=accent if t < 0.8 else coral)

    return _apply_cinema_pass(base_img, glow)
