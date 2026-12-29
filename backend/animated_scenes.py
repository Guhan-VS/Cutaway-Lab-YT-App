"""Articulated 2D animated character & physics simulation scenes inspired by
cinematic curiosity cutaways and Science of Stupid (SOS) slow-motion replays.
All motion is pure deterministic math driven by normalized progress t in [0.0, 1.0].
"""

from __future__ import annotations

import math
from typing import Any

from PIL import ImageDraw


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _ease_out(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: tuple[int, int, int],
    width: int = 5,
    head: float = 16.0,
) -> None:
    if math.hypot(x2 - x1, y2 - y1) < 6:
        return
    draw.line([(x1, y1), (x2, y2)], fill=color, width=width)
    ang = math.atan2(y2 - y1, x2 - x1)
    p1 = (x2 - head * math.cos(ang - 0.48), y2 - head * math.sin(ang - 0.48))
    p2 = (x2 - head * math.cos(ang + 0.48), y2 - head * math.sin(ang + 0.48))
    draw.polygon([(x2, y2), p1, p2], fill=color)


def _rot(px: float, py: float, cx: float, cy: float, angle: float) -> tuple[float, float]:
    s, c = math.sin(angle), math.cos(angle)
    dx, dy = px - cx, py - cy
    return cx + dx * c - dy * s, cy + dx * s + dy * c


def draw_mannequin(
    draw: ImageDraw.ImageDraw,
    hip_x: float,
    hip_y: float,
    scale: float,
    body_color: tuple[int, int, int],
    accent_color: tuple[int, int, int],
    tilt_rad: float = 0.0,
    left_arm_deg: float = -35.0,
    right_arm_deg: float = 35.0,
    left_leg_deg: float = -18.0,
    right_leg_deg: float = 18.0,
    knee_bend_deg: float = 10.0,
    show_com: bool = True,
) -> tuple[float, float]:
    """Draw a clean articulated editorial mannequin figure (head, torso, arms, legs, COM dot).
    Returns world coordinates of its Center of Mass (COM) so force vectors attach accurately.
    """
    torso_len = 56 * scale
    head_r = 17 * scale
    upper_leg = 34 * scale
    lower_leg = 32 * scale
    arm_len = 46 * scale
    limb_w = max(5, int(10 * scale))
    torso_w = max(7, int(14 * scale))

    # Shoulder & head relative to hip
    sh_x, sh_y = _rot(hip_x, hip_y - torso_len, hip_x, hip_y, tilt_rad)
    hd_x, hd_y = _rot(hip_x, hip_y - torso_len - head_r - 6 * scale, hip_x, hip_y, tilt_rad)

    # Legs (two segments so knees visibly bend)
    for deg in (left_leg_deg, right_leg_deg):
        rad1 = math.radians(deg) + tilt_rad
        kx = hip_x + math.sin(rad1) * upper_leg
        ky = hip_y + math.cos(rad1) * upper_leg
        rad2 = rad1 - math.radians(knee_bend_deg)
        fx = kx + math.sin(rad2) * lower_leg
        fy = ky + math.cos(rad2) * lower_leg
        draw.line([(hip_x, hip_y), (kx, ky)], fill=body_color, width=limb_w, joint="curve")
        draw.line([(kx, ky), (fx, fy)], fill=body_color, width=limb_w, joint="curve")
        draw.ellipse([kx - limb_w * 0.48, ky - limb_w * 0.48, kx + limb_w * 0.48, ky + limb_w * 0.48], fill=body_color)
        draw.ellipse([fx - limb_w * 0.55, fy - limb_w * 0.45, fx + limb_w * 0.55, fy + limb_w * 0.45], fill=body_color)

    # Torso
    draw.line([(hip_x, hip_y), (sh_x, sh_y)], fill=body_color, width=torso_w, joint="curve")
    draw.ellipse([hip_x - torso_w * 0.5, hip_y - torso_w * 0.5, hip_x + torso_w * 0.5, hip_y + torso_w * 0.5], fill=body_color)
    draw.ellipse([sh_x - torso_w * 0.5, sh_y - torso_w * 0.5, sh_x + torso_w * 0.5, sh_y + torso_w * 0.5], fill=body_color)

    # Arms
    for deg in (left_arm_deg, right_arm_deg):
        rad = math.radians(deg) + tilt_rad
        hx = sh_x + math.sin(rad) * arm_len
        hy = sh_y + math.cos(rad) * arm_len
        draw.line([(sh_x, sh_y), (hx, hy)], fill=body_color, width=max(4, limb_w - 2), joint="curve")
        draw.ellipse([hx - limb_w * 0.42, hy - limb_w * 0.42, hx + limb_w * 0.42, hy + limb_w * 0.42], fill=body_color)

    # Head
    draw.ellipse([hd_x - head_r, hd_y - head_r, hd_x + head_r, hd_y + head_r], fill=body_color)
    # Visor/eye stripe for clear orientation during spins
    eye_dx = math.cos(tilt_rad) * head_r * 0.48
    eye_dy = math.sin(tilt_rad) * head_r * 0.48
    draw.ellipse([hd_x + eye_dx - 3.5 * scale, hd_y + eye_dy - 3.5 * scale, hd_x + eye_dx + 3.5 * scale, hd_y + eye_dy + 3.5 * scale], fill=accent_color)

    # Center of mass marker inside torso
    com_x = hip_x + (sh_x - hip_x) * 0.42
    com_y = hip_y + (sh_y - hip_y) * 0.42
    if show_com:
        cr = 8 * scale
        draw.ellipse([com_x - cr, com_y - cr, com_x + cr, com_y + cr], fill=accent_color)
    return com_x, com_y


def _draw_replay_hud(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    w: int,
    top_y: int,
    label: str,
    t: float,
    load_font_fn: Any,
    speed_sec: float = 2.4,
) -> None:
    """Subtle Cutaway Lab slow-motion replay timer pill."""
    f = load_font_fn(18, bold=True)
    accent3 = _rgb(theme["accent3"])
    surface = _rgb(theme["surface"])
    ink = _rgb(theme["ink"])
    border = _rgb(theme["border"])
    txt = f"{label}   {t * speed_sec:.2f}s"
    tw = draw.textbbox((0, 0), txt, font=f)[2] + 44
    x1 = int(w * 0.94)
    x0 = x1 - tw
    draw.rounded_rectangle([x0, top_y, x1, top_y + 34], radius=8, fill=surface, outline=border, width=2)
    draw.ellipse([x0 + 12, top_y + 12, x0 + 22, top_y + 22], fill=accent3)
    draw.text((x0 + 30, top_y + 6), txt, font=f, fill=ink)


def _draw_ground(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    w: int,
    ground_y: int,
) -> None:
    pad_x = int(w * 0.05)
    border = _rgb(theme["border"])
    draw.line([(pad_x, ground_y), (w - pad_x, ground_y)], fill=_rgb(theme["muted"]), width=3)
    # Subtle hatching under ground plane
    for x in range(pad_x, w - pad_x, 28):
        draw.line([(x, ground_y), (x - 14, ground_y + 14)], fill=border, width=2)


def render_animated_swing_fail(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = False,
) -> None:
    """SOS-style articulated figure swinging on a pendulum, releasing mid-air,
    flying along a glowing parabola with live Gravity + Momentum arrows, and landing with shockwave.
    """
    ink = _rgb(theme["ink"])
    muted = _rgb(theme["muted"])
    accent = _rgb(theme["accent"])
    accent2 = _rgb(theme["accent2"])
    accent3 = _rgb(theme["accent3"])
    border = _rgb(theme["border"])

    area_h = max(240, content_bottom - content_top)
    ground_y = content_bottom - 26
    pivot_x = int(w * (0.28 if not vertical else 0.30))
    pivot_y = content_top + 48
    rope_len = int(min(area_h * 0.56, 200 if not vertical else 240))
    scale = 0.88 if not vertical else 0.96

    _draw_replay_hud(draw, theme, w, content_top + 4, "SLOW-MO", t, load_font_fn, speed_sec=2.6)
    _draw_ground(draw, theme, w, ground_y)

    # Swing frame crossbar
    draw.line([(pivot_x - 36, pivot_y), (pivot_x - 86, ground_y)], fill=border, width=6)
    draw.line([(pivot_x + 36, pivot_y), (pivot_x + 12, ground_y)], fill=border, width=6)
    draw.line([(pivot_x - 42, pivot_y), (pivot_x + 42, pivot_y)], fill=muted, width=7)
    draw.ellipse([pivot_x - 9, pivot_y - 9, pivot_x + 9, pivot_y + 9], fill=accent)

    release_t = 0.44
    land_t = 0.86

    # Calculate release point
    rel_ang = math.radians(46)
    rel_x = pivot_x + rope_len * math.sin(rel_ang)
    rel_y = pivot_y + rope_len * math.cos(rel_ang)
    land_x = int(w * (0.76 if not vertical else 0.74))
    land_y = ground_y - int(58 * scale)

    # Draw dashed expected arc preview once airborne
    if t >= release_t:
        pts = []
        for s in range(28):
            u = s / 27.0
            px = rel_x + (land_x - rel_x) * u
            py = rel_y + (land_y - rel_y) * u - (110 if not vertical else 130) * math.sin(math.pi * u)
            pts.append((px, py))
        for i in range(0, len(pts) - 1, 2):
            draw.line([pts[i], pts[i + 1]], fill=accent2, width=3)

    f_lbl = load_font_fn(19, bold=True)

    if t < release_t:
        # Swinging back and up
        u = t / release_t
        ang = math.radians(-38 + 84 * (0.5 - 0.5 * math.cos(math.pi * u)))
        seat_x = pivot_x + rope_len * math.sin(ang)
        seat_y = pivot_y + rope_len * math.cos(ang)
        draw.line([(pivot_x, pivot_y), (seat_x, seat_y)], fill=muted, width=4)
        draw.line([(seat_x - 18, seat_y + 4), (seat_x + 18, seat_y + 4)], fill=accent, width=7)
        com_x, com_y = draw_mannequin(
            draw, seat_x, seat_y - 4, scale, ink, accent,
            tilt_rad=-ang * 0.45, left_arm_deg=-130, right_arm_deg=-115,
            left_leg_deg=35, right_leg_deg=48, knee_bend_deg=32,
        )
        _draw_arrow(draw, com_x, com_y, com_x + 68 * math.cos(ang), com_y - 68 * math.sin(ang), accent, width=6)
        draw.text((com_x + 18, com_y - 54), "MOMENTUM", font=f_lbl, fill=accent)
    elif t < land_t:
        # Empty swing keeps swinging slightly behind
        swing_after = rel_ang - math.radians(28) * math.sin((t - release_t) * 6.0)
        ex = pivot_x + rope_len * math.sin(swing_after)
        ey = pivot_y + rope_len * math.cos(swing_after)
        draw.line([(pivot_x, pivot_y), (ex, ey)], fill=border, width=3)
        draw.line([(ex - 16, ey + 4), (ex + 16, ey + 4)], fill=border, width=5)

        # Airborne flying & rotating figure
        u = (t - release_t) / (land_t - release_t)
        fx = rel_x + (land_x - rel_x) * u
        fy = rel_y + (land_y - rel_y) * u - (110 if not vertical else 130) * math.sin(math.pi * u)
        spin = math.radians(220 * u)
        # Motion ghost trail
        for g in (0.18, 0.10):
            ug = max(0.0, u - g)
            gx = rel_x + (land_x - rel_x) * ug
            gy = rel_y + (land_y - rel_y) * ug - (110 if not vertical else 130) * math.sin(math.pi * ug)
            draw.ellipse([gx - 10, gy - 10, gx + 10, gy + 10], fill=border)

        com_x, com_y = draw_mannequin(
            draw, fx, fy, scale, ink, accent3,
            tilt_rad=spin, left_arm_deg=-155, right_arm_deg=110,
            left_leg_deg=-40, right_leg_deg=35, knee_bend_deg=25,
        )
        # Live Gravity & Velocity arrows
        _draw_arrow(draw, com_x, com_y, com_x, com_y + 84, accent3, width=6)
        draw.text((com_x + 12, com_y + 52), "GRAVITY", font=f_lbl, fill=accent3)
        _draw_arrow(draw, com_x, com_y, com_x + 86, com_y - 12, accent, width=6)
        draw.text((com_x + 54, com_y - 52), "FORWARD V", font=f_lbl, fill=accent)
        # Release marker badge
        draw.ellipse([rel_x - 8, rel_y - 8, rel_x + 8, rel_y + 8], outline=accent, width=3)
        draw.text((rel_x - 42, rel_y - 44), "RELEASE!", font=f_lbl, fill=accent)
    else:
        # Impact shockwave & crumpled landing
        u = _clamp((t - land_t) / (1.0 - land_t))
        swing_after = math.radians(10)
        ex = pivot_x + rope_len * math.sin(swing_after)
        ey = pivot_y + rope_len * math.cos(swing_after)
        draw.line([(pivot_x, pivot_y), (ex, ey)], fill=border, width=3)
        draw.line([(ex - 16, ey + 4), (ex + 16, ey + 4)], fill=border, width=5)

        # Expanding shockwave rings
        r1 = int(20 + 95 * _ease_out(u))
        r2 = int(10 + 62 * _ease_out(u))
        draw.ellipse([land_x - r1, ground_y - r1 // 3, land_x + r1, ground_y + r1 // 3], outline=accent3, width=4)
        draw.ellipse([land_x - r2, ground_y - r2 // 3, land_x + r2, ground_y + r2 // 3], outline=accent, width=3)

        draw_mannequin(
            draw, land_x, ground_y - 18 * scale, scale, ink, accent3,
            tilt_rad=math.radians(82), left_arm_deg=-90, right_arm_deg=110,
            left_leg_deg=-25, right_leg_deg=18, knee_bend_deg=55,
        )
        draw.text((land_x - 62, ground_y - 115), "IMPACT!", font=load_font_fn(28, bold=True), fill=accent3)


def render_animated_tipping_fail(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = False,
) -> None:
    """Cutaway Lab tipping physics: Center of Mass (COM) shifts outside support base -> Torque spins figure down."""
    ink = _rgb(theme["ink"])
    muted = _rgb(theme["muted"])
    accent = _rgb(theme["accent"])
    accent2 = _rgb(theme["accent2"])
    accent3 = _rgb(theme["accent3"])

    ground_y = content_bottom - 30
    scale = 1.15 if not vertical else 1.25
    pivot_x = int(w * (0.44 if not vertical else 0.42))
    pivot_y = ground_y

    _draw_replay_hud(draw, theme, w, content_top + 4, "PHYSICS CAM", t, load_font_fn, speed_sec=1.8)
    _draw_ground(draw, theme, w, ground_y)

    # Support base bracket
    base_half = int(42 * scale)
    draw.rounded_rectangle([pivot_x - base_half, ground_y - 8, pivot_x + base_half, ground_y + 4], radius=4, fill=accent2)
    f_lbl = load_font_fn(19, bold=True)
    draw.text((pivot_x - 56, ground_y + 10), "SUPPORT BASE", font=load_font_fn(15, bold=True), fill=accent2)

    # Smooth tilt: leans slowly past 20 deg tipping point, then accelerates downward!
    if t < 0.45:
        tilt_deg = 22.0 * (t / 0.45)
        state_col = accent2
        status = "BALANCED"
    else:
        u = (t - 0.45) / 0.55
        tilt_deg = 22.0 + 66.0 * (u ** 1.7)
        state_col = accent3
        status = "TIPPING! TORQUE > 0"

    tilt_rad = math.radians(tilt_deg)
    # Pivot around front edge of base once leaning past balance
    hip_dist = 64 * scale
    hip_x = pivot_x + math.sin(tilt_rad) * hip_dist
    hip_y = pivot_y - math.cos(tilt_rad) * hip_dist

    com_x, com_y = draw_mannequin(
        draw, hip_x, hip_y, scale, ink, state_col,
        tilt_rad=tilt_rad, left_arm_deg=-105 if t > 0.45 else -30,
        right_arm_deg=115 if t > 0.45 else 25,
        left_leg_deg=-6, right_leg_deg=10, knee_bend_deg=8,
    )

    # Plumb line dropping straight down from Center of Mass to show if it's inside or outside base
    for y in range(int(com_y), ground_y, 14):
        draw.line([(com_x, y), (com_x, min(ground_y, y + 8))], fill=state_col, width=3)
    draw.ellipse([com_x - 8, ground_y - 8, com_x + 8, ground_y + 8], fill=state_col)

    # Gravity arrow from COM
    _draw_arrow(draw, com_x, com_y, com_x, com_y + 72, state_col, width=6)
    draw.text((com_x + 48, com_y + 4), "CENTER OF MASS", font=f_lbl, fill=state_col)

    # Curved torque indicator when tipping
    if t >= 0.45:
        ar = int(115 * scale)
        draw.arc([pivot_x - ar, pivot_y - ar, pivot_x + ar, pivot_y + ar], start=280, end=330, fill=accent, width=5)
        draw.text((pivot_x + int(ar * 0.92), pivot_y - int(ar * 1.12)), "TORQUE SPIN", font=f_lbl, fill=accent)

    # Status indicator pill
    badge_x = int(w * 0.06)
    badge_y = content_top + 16
    draw.text((badge_x, badge_y), status, font=load_font_fn(24, bold=True), fill=state_col)
    if t >= 0.45:
        draw.text((badge_x, badge_y + 34), "COM crossed outside the support base", font=load_font_fn(18, bold=False), fill=muted)
    else:
        draw.text((badge_x, badge_y + 34), "COM stays directly above the feet", font=load_font_fn(18, bold=False), fill=muted)


def render_animated_impact_recoil(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = False,
) -> None:
    """Newton's 3rd law scene: rushing figure hits barrier,
    triggers glowing shockwave ring, compression, recoil bounce, and G-force spike gauge!
    """
    ink = _rgb(theme["ink"])
    muted = _rgb(theme["muted"])
    accent = _rgb(theme["accent"])
    accent2 = _rgb(theme["accent2"])
    accent3 = _rgb(theme["accent3"])
    surface = _rgb(theme["surface"])
    border = _rgb(theme["border"])

    ground_y = content_bottom - 34
    scale = 1.02 if not vertical else 1.1
    wall_x = int(w * (0.64 if not vertical else 0.70))
    _draw_replay_hud(draw, theme, w, content_top + 4, "IMPACT CAM", t, load_font_fn, speed_sec=1.5)
    _draw_ground(draw, theme, w, ground_y)

    # Barrier / target wall
    draw.rounded_rectangle([wall_x, content_top + 68, wall_x + 36, ground_y], radius=6, fill=surface, outline=border, width=3)

    impact_t = 0.50
    f_lbl = load_font_fn(19, bold=True)
    hip_y = ground_y - int(62 * scale)

    if t < impact_t:
        u = t / impact_t
        fx = int(w * 0.16) + (wall_x - int(w * 0.16) - 42 * scale) * (u ** 1.35)
        com_x, com_y = draw_mannequin(
            draw, fx, hip_y, scale, ink, accent,
            tilt_rad=math.radians(22), left_arm_deg=-75, right_arm_deg=65,
            left_leg_deg=-42 * math.sin(u * 12), right_leg_deg=42 * math.sin(u * 12), knee_bend_deg=26,
        )
        _draw_arrow(draw, com_x, com_y, com_x + 88, com_y, accent, width=7)
        draw.text((com_x - 24, com_y - 68), "ACTION FORCE ->", font=f_lbl, fill=accent)
        g_level = 0.12 + 0.1 * u
    else:
        u = (t - impact_t) / (1.0 - impact_t)
        recoil = 110 * _ease_out(u)
        fx = wall_x - 42 * scale - recoil
        # Shockwave rings radiating from wall contact
        for off in (0, 26):
            rad = int(16 + (130 - off) * _ease_out(u))
            col = accent3 if off == 0 else accent
            draw.ellipse([wall_x - rad, hip_y - rad, wall_x + rad, hip_y + rad], outline=col, width=4)

        com_x, com_y = draw_mannequin(
            draw, fx, hip_y, scale, ink, accent3,
            tilt_rad=math.radians(-26 * _ease_out(u)), left_arm_deg=-130, right_arm_deg=-95,
            left_leg_deg=-24, right_leg_deg=34, knee_bend_deg=22,
        )
        _draw_arrow(draw, wall_x - 6, com_y - 10, com_x - 62, com_y - 10, accent3, width=7)
        draw.text((max(int(w * 0.06), com_x - 130), com_y - 132), "<- EQUAL RECOIL", font=f_lbl, fill=accent3)
        _draw_arrow(draw, wall_x + 42, com_y - 10, wall_x + 115, com_y - 10, accent2, width=7)
        g_level = max(0.25, 0.96 - 0.55 * u)

    # Live G-force pressure meter bar on bottom-left/top-left
    mx = int(w * 0.06)
    my = content_top + 16
    mw = 230 if not vertical else 260
    draw.text((mx, my), "PEAK FORCE METER", font=load_font_fn(15, bold=True), fill=muted)
    draw.rounded_rectangle([mx, my + 24, mx + mw, my + 48], radius=8, fill=surface, outline=border, width=2)
    fill_col = accent3 if g_level > 0.6 else accent2
    draw.rounded_rectangle([mx + 3, my + 27, mx + int((mw - 6) * g_level), my + 45], radius=6, fill=fill_col)


def render_animated_chain_reaction(
    draw: ImageDraw.ImageDraw,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = False,
) -> None:
    """Domino chain-reaction physics: each trigger block tips into the next
    in exact sequence, showing energy transferring forward until the final payoff snaps!
    """
    items = (items or [
        {"label": "Trigger"}, {"label": "Buildup"}, {"label": "Tipping"}, {"label": "Payoff"}
    ])[:4]
    n = len(items)
    ink = _rgb(theme["ink"])
    muted = _rgb(theme["muted"])
    accent = _rgb(theme["accent"])
    accent2 = _rgb(theme["accent2"])
    accent3 = _rgb(theme["accent3"])
    surface = _rgb(theme["surface"])
    border = _rgb(theme["border"])

    ground_y = content_bottom - 38
    _draw_replay_hud(draw, theme, w, content_top + 4, "CHAIN REACTION", t, load_font_fn, speed_sec=2.0)
    _draw_ground(draw, theme, w, ground_y)

    pad_left = int(w * 0.12)
    pad_right = int(w * 0.22)
    span = w - pad_left - pad_right
    spacing = span / max(1, n - 1) if n > 1 else 0
    block_w = 50 if not vertical else 44
    block_h = 158 if not vertical else 182
    f_lbl = load_font_fn(20 if not vertical else 18, bold=True)
    f_sub = load_font_fn(15, bold=False)

    # Energy wave glowing ball flying above blocks as each tips
    wave_x = pad_left + span * _clamp(t * 1.1)
    draw.ellipse([wave_x - 10, ground_y - block_h - 46, wave_x + 10, ground_y - block_h - 26], fill=accent)

    for i, item in enumerate(items):
        px = pad_left + i * spacing
        trigger_t = (i / max(1, n)) * 0.72
        if t < trigger_t:
            ang = 0.0
            col = border
        else:
            u = _clamp((t - trigger_t) / 0.28)
            max_ang = 52.0 if i < n - 1 else 78.0
            ang = math.radians(max_ang * _ease_out(u))
            col = accent3 if i == n - 1 else (accent if i % 2 == 0 else accent2)

        # Rotate domino rectangle around bottom-right corner
        pivot = (px + block_w / 2, ground_y)
        corners = [
            (px - block_w / 2, ground_y),
            (px + block_w / 2, ground_y),
            (px + block_w / 2, ground_y - block_h),
            (px - block_w / 2, ground_y - block_h),
        ]
        rcorners = [_rot(cx, cy, pivot[0], pivot[1], ang) for cx, cy in corners]
        draw.polygon(rcorners, fill=surface, outline=col, width=4)

        lbl = str(item.get("label", f"Step {i+1}"))[:16]
        lw = draw.textbbox((0, 0), lbl, font=f_lbl)[2]
        draw.text((px - lw // 2, ground_y + 10), lbl, font=f_lbl, fill=ink if t >= trigger_t else muted)
        det = str(item.get("year") or f"0{i+1}")[:8]
        dw = draw.textbbox((0, 0), det, font=f_sub)[2]
        draw.text((px - dw // 2, ground_y - block_h - 74), det, font=f_sub, fill=col)

    # Final impact burst on last block
    if t >= 0.78:
        bx = pad_left + (n - 1) * spacing + 42
        by = ground_y - 36
        u = _clamp((t - 0.78) / 0.22)
        rr = int(16 + 56 * _ease_out(u))
        draw.ellipse([bx - rr, by - rr, bx + rr, by + rr], outline=accent3, width=4)
