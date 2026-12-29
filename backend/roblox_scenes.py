"""Original 24fps blocky sandbox / obby physics animation scenes for 9:16 Shorts.

Explains real-world physics, engineering, and everyday concepts using:
- Chunky 3D-shaded studded obby blocks, floating islands, spawn/checkpoint pads
- Articulated R6-style blocky avatars with reactive expressions and limb physics
- Live sandbox HUD badges (STUDS/S, GRAVITY, COM, STAGE), force arrows, and
  floating impact callouts
- Kinetic-Sharp easing curves, soft bloom highlights, and decaying impact shake
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from backend.motion_curves import ease_enter, ease_move, ease_pop, follow_through_t, window


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _mix(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = _clamp(t)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _draw_sky_backdrop(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    w: int,
    top_y: int,
    bot_y: int,
    t: float,
    mood: str = "day",
) -> None:
    """Paint a crisp vibrant sandbox sky with soft scrolling blocky clouds inside the stage."""
    top_y = max(0, top_y)
    bot_y = min(img.height, bot_y)
    sh = max(1, bot_y - top_y)

    if mood == "sunset":
        c_top = _rgb("#1F2A44")
        c_mid = _rgb("#4B3F6B")
        c_bot = _rgb("#D97A54")
    elif mood == "lava":
        c_top = _rgb("#161B26")
        c_mid = _rgb("#2A2233")
        c_bot = _rgb("#5A2722")
    else:
        c_top = _rgb("#1D4E89")
        c_mid = _rgb("#3B8EC2")
        c_bot = _rgb("#9CE0F5")

    # Vertical gradient using numpy slice for crisp speed
    yy = np.linspace(0.0, 1.0, sh, dtype=np.float32)[:, None]
    grad = np.zeros((sh, w, 3), dtype=np.uint8)
    for ch in range(3):
        upper = c_top[ch] * (1.0 - yy * 2.0) + c_mid[ch] * (yy * 2.0)
        lower = c_mid[ch] * (1.0 - (yy - 0.5) * 2.0) + c_bot[ch] * ((yy - 0.5) * 2.0)
        vals = np.where(yy < 0.5, upper, lower)
        grad[:, :, ch] = np.clip(vals, 0, 255).astype(np.uint8)
    strip = Image.fromarray(grad, mode="RGB")
    img.paste(strip, (0, top_y))

    # Subtle glowing sun/moon disc
    sx = int(w * 0.78)
    sy = top_y + int(sh * 0.16)
    sun_col = _rgb("#FFF4C2") if mood != "lava" else _rgb("#FF9C6B")
    draw.ellipse([sx - 44, sy - 44, sx + 44, sy + 44], fill=_mix(c_mid, sun_col, 0.35))
    draw.ellipse([sx - 26, sy - 26, sx + 26, sy + 26], fill=sun_col)

    # Scrolling chunky clouds
    cloud_col = (240, 248, 255) if mood == "day" else _mix(c_mid, (255, 224, 210), 0.55)
    cloud_sh = _mix(cloud_col, c_mid, 0.25)
    for idx, (base_x, ry, cw, ch, speed) in enumerate([
        (0.18, 0.16, 98, 24, 0.22),
        (0.62, 0.26, 120, 28, 0.16),
        (0.86, 0.11, 76, 20, 0.28),
    ]):
        cx = int(((base_x - t * speed) % 1.3 - 0.15) * w)
        cy = top_y + int(sh * ry)
        draw.rectangle([cx - cw // 2, cy + 8, cx + cw // 2, cy + ch], fill=cloud_sh)
        draw.rectangle([cx - cw // 2, cy, cx + cw // 2, cy + ch - 4], fill=cloud_col)
        draw.rectangle([cx - cw // 4, cy - 12, cx + cw // 4, cy + 4], fill=cloud_col)

    # Frame border around stage
    draw.rectangle([0, top_y, w, top_y + 3], fill=_rgb("#11161D"))
    draw.rectangle([0, bot_y - 3, w, bot_y], fill=_rgb("#11161D"))


def _draw_stud_block(
    draw: ImageDraw.ImageDraw,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    color: tuple[int, int, int],
    top_depth: float = 14.0,
    studs: int = 4,
    outline: tuple[int, int, int] = (17, 22, 29),
    stud_style: str = "round",
) -> None:
    """Draw a 3D-shaded chunky plastic obby block with raised top studs."""
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return
    top_col = _mix(color, (255, 255, 255), 0.28)
    front_col = color
    side_col = _mix(color, (0, 0, 0), 0.26)
    d = min(top_depth, (y1 - y0) * 0.45)

    # Top extruded face
    top_poly = [(x0, y0), (x0 + d * 0.85, y0 - d), (x1 + d * 0.85, y0 - d), (x1, y0)]
    draw.polygon(top_poly, fill=top_col, outline=outline)
    # Right side face
    side_poly = [(x1, y0), (x1 + d * 0.85, y0 - d), (x1 + d * 0.85, y1 - d), (x1, y1)]
    draw.polygon(side_poly, fill=side_col, outline=outline)
    # Front face
    draw.rectangle([x0, y0, x1, y1], fill=front_col, outline=outline, width=2)
    # Specular bevel strip
    draw.line([(x0 + 3, y0 + 3), (x1 - 3, y0 + 3)], fill=_mix(color, (255, 255, 255), 0.42), width=2)

    # Raised studs along top face
    if studs > 0 and (x1 - x0) > 28:
        bw = (x1 - x0) / studs
        for i in range(studs):
            sx = x0 + (i + 0.5) * bw + d * 0.42
            sy = y0 - d * 0.52
            rw = min(9.0, bw * 0.27)
            rh = max(3.0, d * 0.25)
            stud_hi = _mix(top_col, (255, 255, 255), 0.32)
            stud_sh = _mix(color, (0, 0, 0), 0.2)
            draw.ellipse([sx - rw, sy - rh + 2, sx + rw, sy + rh + 2], fill=stud_sh)
            draw.ellipse([sx - rw, sy - rh, sx + rw, sy + rh], fill=stud_hi, outline=outline, width=1)


def _draw_spawn_pad(
    draw: ImageDraw.ImageDraw,
    cx: float,
    y_top: float,
    width: float = 104.0,
) -> None:
    """Draw a glowing studio Spawn/Checkpoint pad."""
    x0 = cx - width * 0.5
    x1 = cx + width * 0.5
    _draw_stud_block(draw, x0, y_top, x1, y_top + 14, _rgb("#D7DDE5"), top_depth=12, studs=0)
    # Classic ring icon on top
    draw.ellipse([cx - 22, y_top - 10, cx + 22, y_top - 1], outline=_rgb("#20C997"), width=3)
    draw.ellipse([cx - 10, y_top - 8, cx + 10, y_top - 3], fill=_rgb("#20C997"))


def _draw_block_part(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    w: float,
    h: float,
    angle_rad: float,
    fill: tuple[int, int, int],
    outline: tuple[int, int, int] = (17, 22, 29),
    width: int = 2,
) -> list[tuple[float, float]]:
    """Draw a rotated beveled rectangle centered at (cx, cy)."""
    hw, hh = w * 0.5, h * 0.5
    ca, sa = math.cos(angle_rad), math.sin(angle_rad)
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    pts = [(cx + px * ca - py * sa, cy + px * sa + py * ca) for px, py in corners]
    draw.polygon(pts, fill=fill, outline=outline)
    # Top edge highlight for plastic sheen
    draw.line([pts[0], pts[1]], fill=_mix(fill, (255, 255, 255), 0.35), width=2)
    # Side shade edge
    draw.line([pts[1], pts[2]], fill=_mix(fill, (0, 0, 0), 0.25), width=2)
    draw.polygon(pts, outline=outline)
    return pts


def _draw_blocky_avatar(
    draw: ImageDraw.ImageDraw,
    hip_x: float,
    hip_y: float,
    scale: float = 1.0,
    body_tilt: float = 0.0,
    arm_swing: float = 0.0,
    leg_swing: float = 0.0,
    expression: str = "happy",
    shirt_col: tuple[int, int, int] = (232, 162, 58),
    pants_col: tuple[int, int, int] = (52, 96, 168),
    skin_col: tuple[int, int, int] = (247, 210, 92),
    facing: int = 1,
) -> None:
    """Draw an original articulated R6-style blocky sandbox character."""
    s = scale
    torso_w, torso_h = 34 * s, 40 * s
    leg_w, leg_h = 15 * s, 38 * s
    arm_w, arm_h = 13 * s, 36 * s
    head_s = 28 * s

    ca, sa = math.cos(body_tilt), math.sin(body_tilt)

    def rot(lx: float, ly: float) -> tuple[float, float]:
        return hip_x + lx * ca - ly * sa, hip_y + lx * sa + ly * ca

    outline = (17, 22, 29)
    back_arm_col = _mix(skin_col, (0, 0, 0), 0.14)
    back_leg_col = _mix(pants_col, (0, 0, 0), 0.18)

    # Back leg
    bl_hip = rot(-7 * s * facing, 0)
    bl_ang = body_tilt - leg_swing
    bl_cx = bl_hip[0] - math.sin(bl_ang) * leg_h * 0.5
    bl_cy = bl_hip[1] + math.cos(bl_ang) * leg_h * 0.5
    _draw_block_part(draw, bl_cx, bl_cy, leg_w, leg_h, bl_ang, back_leg_col, outline)

    # Back arm
    ba_sh = rot(-19 * s * facing, -torso_h + 7 * s)
    ba_ang = body_tilt + arm_swing
    ba_cx = ba_sh[0] - math.sin(ba_ang) * arm_h * 0.45
    ba_cy = ba_sh[1] + math.cos(ba_ang) * arm_h * 0.45
    _draw_block_part(draw, ba_cx, ba_cy, arm_w, arm_h, ba_ang, back_arm_col, outline)

    # Front leg
    fl_hip = rot(7 * s * facing, 0)
    fl_ang = body_tilt + leg_swing
    fl_cx = fl_hip[0] - math.sin(fl_ang) * leg_h * 0.5
    fl_cy = fl_hip[1] + math.cos(fl_ang) * leg_h * 0.5
    _draw_block_part(draw, fl_cx, fl_cy, leg_w, leg_h, fl_ang, pants_col, outline)

    # Torso
    tcx, tcy = rot(0, -torso_h * 0.5)
    _draw_block_part(draw, tcx, tcy, torso_w, torso_h, body_tilt, shirt_col, outline)
    # Minimal Cutaway Lab emblem stripe across chest
    em_x, em_y = rot(0, -torso_h * 0.56)
    _draw_block_part(draw, em_x, em_y, torso_w * 0.65, 6 * s, body_tilt, _rgb("#4FA8A0"), outline)

    # Head (slightly rounded yellow block)
    hcx, hcy = rot(0, -torso_h - head_s * 0.52)
    r_head = head_s * 0.5
    draw.rounded_rectangle(
        [hcx - r_head, hcy - r_head, hcx + r_head, hcy + r_head],
        radius=max(3, int(7 * s)),
        fill=skin_col,
        outline=outline,
        width=2,
    )
    # Highlight crescent
    draw.arc(
        [hcx - r_head + 3, hcy - r_head + 3, hcx + r_head - 3, hcy + r_head - 3],
        start=200,
        end=310,
        fill=_mix(skin_col, (255, 255, 255), 0.5),
        width=2,
    )
    # Face features oriented toward facing direction
    fx = hcx + 4 * s * facing
    fy = hcy - 1 * s
    eye_r = max(1.6, 2.5 * s)
    if expression == "oof":
        # X_X eyes + O mouth
        for ex in (fx - 5 * s, fx + 5 * s):
            draw.line([(ex - 2.5 * s, fy - 4 * s), (ex + 2.5 * s, fy + 1 * s)], fill=outline, width=2)
            draw.line([(ex + 2.5 * s, fy - 4 * s), (ex - 2.5 * s, fy + 1 * s)], fill=outline, width=2)
        draw.ellipse([fx - 3.5 * s, fy + 3 * s, fx + 3.5 * s, fy + 9 * s], fill=outline)
    elif expression == "shock":
        for ex in (fx - 5 * s, fx + 5 * s):
            draw.ellipse([ex - eye_r, fy - 3 * s - eye_r, ex + eye_r, fy - 3 * s + eye_r], fill=outline)
            draw.line([(ex - 4 * s, fy - 8 * s), (ex + 4 * s, fy - 7 * s)], fill=outline, width=2)
        draw.ellipse([fx - 3 * s, fy + 2 * s, fx + 3 * s, fy + 9 * s], fill=outline)
    else:
        for ex in (fx - 5 * s, fx + 5 * s):
            draw.ellipse([ex - eye_r, fy - 2.5 * s - eye_r, ex + eye_r, fy - 2.5 * s + eye_r], fill=outline)
        draw.arc([fx - 6 * s, fy + 0.5 * s, fx + 6 * s, fy + 7.5 * s], start=15, end=165, fill=outline, width=2)

    # Front arm
    fa_sh = rot(19 * s * facing, -torso_h + 7 * s)
    fa_ang = body_tilt - arm_swing
    fa_cx = fa_sh[0] - math.sin(fa_ang) * arm_h * 0.45
    fa_cy = fa_sh[1] + math.cos(fa_ang) * arm_h * 0.45
    _draw_block_part(draw, fa_cx, fa_cy, arm_w, arm_h, fa_ang, skin_col, outline)


def _draw_force_arrow(
    draw: ImageDraw.ImageDraw,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    color: tuple[int, int, int],
    label: str,
    load_font_fn: Any,
    width: int = 5,
) -> None:
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 10:
        return
    draw.line([(x0, y0), (x1, y1)], fill=(17, 22, 29), width=width + 4)
    draw.line([(x0, y0), (x1, y1)], fill=color, width=width)
    ang = math.atan2(dy, dx)
    hl = 16.0
    p_l = (x1 - hl * math.cos(ang - 0.5), y1 - hl * math.sin(ang - 0.5))
    p_r = (x1 - hl * math.cos(ang + 0.5), y1 - hl * math.sin(ang + 0.5))
    draw.polygon([(x1, y1), p_l, p_r], fill=color, outline=(17, 22, 29))
    if label:
        f = load_font_fn(17, bold=True)
        tw = draw.textbbox((0, 0), label, font=f)[2]
        lx = x1 - tw * 0.5 if abs(dx) < abs(dy) else x1 + (10 if dx >= 0 else -tw - 10)
        ly = y1 + (6 if dy >= 0 else -26) if abs(dx) < abs(dy) else y1 - 12
        draw.rounded_rectangle([lx - 6, ly - 3, lx + tw + 6, ly + 22], radius=5, fill=(17, 22, 29))
        draw.text((lx, ly - 1), label, font=f, fill=color)


def _draw_hud(
    draw: ImageDraw.ImageDraw,
    w: int,
    top_y: int,
    label: str,
    value: str,
    load_font_fn: Any,
    accent: tuple[int, int, int],
) -> None:
    f_l = load_font_fn(14, bold=True)
    f_v = load_font_fn(20, bold=True)
    tw_l = draw.textbbox((0, 0), label, font=f_l)[2]
    tw_v = draw.textbbox((0, 0), value, font=f_v)[2]
    bw = max(tw_l, tw_v) + 28
    x0 = int(w * 0.05)
    y0 = top_y + 14
    draw.rounded_rectangle([x0, y0, x0 + bw, y0 + 52], radius=10, fill=(17, 22, 29), outline=accent, width=2)
    draw.text((x0 + 14, y0 + 6), label, font=f_l, fill=(163, 177, 194))
    draw.text((x0 + 14, y0 + 23), value, font=f_v, fill=accent)


def _draw_stage_pill(
    draw: ImageDraw.ImageDraw,
    w: int,
    top_y: int,
    text: str,
    load_font_fn: Any,
    col: tuple[int, int, int],
) -> None:
    f = load_font_fn(15, bold=True)
    bbox = draw.textbbox((0, 0), text, font=f)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    bw = tw + 42
    bh = 36
    x1 = int(w * 0.95)
    y0 = top_y + 14
    draw.rounded_rectangle([x1 - bw, y0, x1, y0 + bh], radius=8, fill=(17, 22, 29), outline=col, width=2)
    draw.ellipse([x1 - bw + 12, y0 + (bh - 10) // 2, x1 - bw + 22, y0 + (bh + 10) // 2], fill=col)
    draw.text((x1 - bw + 29, y0 + (bh - th) // 2 - bbox[1]), text, font=f, fill=(242, 245, 248))


def _apply_shake(img: Image.Image, dx: int, dy: int) -> Image.Image:
    if not dx and not dy:
        return img
    out = Image.new("RGB", img.size, (17, 22, 29))
    out.paste(img, (dx, dy))
    return out


def render_roblox_obby_jump(
    img: Image.Image,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = True,
) -> Image.Image:
    """Blocky avatar launches across an obby gap showing Jump Power vs Gravity Arc."""
    draw = ImageDraw.Draw(img)
    _draw_sky_backdrop(img, draw, w, content_top, content_bottom, t, mood="day")
    sh = content_bottom - content_top
    ground_y = content_top + int(sh * 0.72)

    # Start & destination studded islands
    left_x1 = int(w * 0.34)
    right_x0 = int(w * 0.66)
    _draw_stud_block(draw, int(w * 0.04), ground_y, left_x1, ground_y + 68, _rgb("#32B87A"), top_depth=16, studs=4)
    _draw_spawn_pad(draw, w * 0.16, ground_y - 2, width=84)
    _draw_stud_block(draw, right_x0, ground_y - 16, int(w * 0.96), ground_y + 52, _rgb("#4B9BFF"), top_depth=16, studs=4)
    # Floating green checkpoint flag on target block
    fx = int(w * 0.85)
    draw.rectangle([fx - 3, ground_y - 98, fx + 3, ground_y - 20], fill=_rgb("#E6ECF2"), outline=(17, 22, 29))
    draw.polygon([(fx + 3, ground_y - 96), (fx + 44, ground_y - 82), (fx + 3, ground_y - 68)], fill=_rgb("#20C997"), outline=(17, 22, 29))

    # Jump trajectory curve (0 -> 1 over t)
    run_u = window(t, 0.0, 0.24)
    air_u = window(t, 0.24, 0.74)
    land_u = window(t, 0.74, 1.0)

    sx0, sx1 = w * 0.14, w * 0.31
    ex, ey = w * 0.76, ground_y - 16 - 42

    # Draw dashed ideal arc ahead of avatar
    arc_pts = []
    for i in range(28):
        u = i / 27.0
        px = sx1 + (ex - sx1) * u
        py = (ground_y - 42) + (ey - (ground_y - 42)) * u - math.sin(u * math.pi) * sh * 0.34
        arc_pts.append((px, py))
    for i in range(0, len(arc_pts) - 1, 2):
        draw.line([arc_pts[i], arc_pts[i + 1]], fill=_rgb("#FFE066"), width=3)

    # Avatar position & animation state
    scale = 0.96 if vertical else 1.05
    if t < 0.24:
        hx = sx0 + (sx1 - sx0) * ease_move(run_u)
        hy = ground_y - 38 * scale
        bob = abs(math.sin(run_u * math.pi * 3.0)) * 6.0
        hy -= bob
        tilt = 0.16
        swing = math.sin(run_u * math.pi * 3.0) * 0.65
        expr = "happy"
        vy_label = "50.0"
        stage = "RUN UP"
    elif t < 0.74:
        hx = sx1 + (ex - sx1) * air_u
        hy = (ground_y - 38 * scale) + (ey - (ground_y - 38 * scale)) * air_u - math.sin(air_u * math.pi) * sh * 0.34
        tilt = -0.18 + air_u * 0.42
        swing = 0.55 * (1.0 - air_u)
        expr = "shock" if 0.35 < air_u < 0.78 else "happy"
        # Vertical velocity decreases as gravity pulls down
        vy = 50.0 - air_u * 100.0
        vy_label = f"{vy:+.0f}"
        stage = "GRAVITY PULL"
    else:
        hx = ex + ease_enter(land_u) * 20
        squish = math.sin(min(1.0, land_u * 3.0) * math.pi) * 8.0
        hy = ground_y - 16 - 38 * scale + squish
        tilt = 0.08 * (1.0 - ease_enter(land_u))
        swing = 0.0
        expr = "happy"
        vy_label = "0"
        stage = "LANDED!"

    # Soft ground shadow
    sh_y = ground_y - 2 if hx < w * 0.5 else ground_y - 18
    sh_scale = max(0.35, 1.0 - abs(sh_y - hy) / (sh * 0.8))
    sw = 28 * sh_scale
    if (hx < left_x1 + 12) or (hx > right_x0 - 12):
        draw.ellipse([hx - sw, sh_y - 5, hx + sw, sh_y + 5], fill=_rgb("#14281E"))

    # Airborne force arrows
    if 0.24 <= t < 0.74:
        _draw_force_arrow(draw, hx, hy + 28, hx, hy + 96, _rgb("#FF6B6B"), "GRAVITY", load_font_fn, width=5)
        if air_u < 0.55:
            _draw_force_arrow(draw, hx + 26, hy - 14, hx + 90, hy - 38, _rgb("#51CF66"), "VX + JUMP", load_font_fn, width=4)

    # Landing shockwave ring
    if 0.74 <= t < 0.96:
        lu = (t - 0.74) / 0.22
        rr = 20 + lu * 58
        draw.ellipse([ex - rr, ground_y - 24 - lu * 10, ex + rr, ground_y - 6 + lu * 10], outline=_rgb("#FFE066"), width=3)

    _draw_blocky_avatar(draw, hx, hy, scale=scale, body_tilt=tilt, arm_swing=swing, leg_swing=swing, expression=expr)

    # Impact celebration badge (vertically centered cleanly via textbbox)
    if t >= 0.74:
        pop = ease_pop(min(1.0, (t - 0.74) / 0.2))
        f_p = load_font_fn(int(22 + 8 * pop), bold=True)
        txt = "SAFE LANDING!"
        bbox = draw.textbbox((0, 0), txt, font=f_p)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad_x, pad_y = 18, 12
        bx0 = int(w * 0.5 - tw * 0.5 - pad_x)
        by0 = content_top + int(sh * 0.22)
        bx1 = bx0 + tw + pad_x * 2
        by1 = by0 + th + pad_y * 2
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=10, fill=(17, 22, 29), outline=_rgb("#20C997"), width=3)
        draw.text((bx0 + pad_x - bbox[0], by0 + pad_y - bbox[1]), txt, font=f_p, fill=_rgb("#20C997"))

    _draw_hud(draw, w, content_top, "VERTICAL VELOCITY", f"{vy_label} STUDS/S", load_font_fn, _rgb("#FFE066"))
    _draw_stage_pill(draw, w, content_top, stage, load_font_fn, _rgb("#20C997"))
    return img


def render_roblox_speed_ramp(
    img: Image.Image,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = True,
) -> Image.Image:
    """Speed Coil avatar races down a neon studded ramp, showing momentum & stopping distance."""
    draw = ImageDraw.Draw(img)
    _draw_sky_backdrop(img, draw, w, content_top, content_bottom, t, mood="sunset")
    sh = content_bottom - content_top
    top_plat_y = content_top + int(sh * 0.36)
    floor_y = content_top + int(sh * 0.76)

    # Diagonal stepped neon ramp
    ramp_x0, ramp_x1 = int(w * 0.08), int(w * 0.52)
    steps = 7
    for i in range(steps):
        u0 = i / steps
        u1 = (i + 1) / steps
        bx0 = ramp_x0 + (ramp_x1 - ramp_x0) * u0
        bx1 = ramp_x0 + (ramp_x1 - ramp_x0) * u1 + 4
        by = top_plat_y + (floor_y - top_plat_y) * u1
        col = _rgb("#E8A23A") if i % 2 == 0 else _rgb("#3BC9DB")
        _draw_stud_block(draw, bx0, by, bx1, floor_y + 38, col, top_depth=12, studs=1)

    # Flat runway + target wall
    _draw_stud_block(draw, ramp_x1 - 4, floor_y, int(w * 0.96), floor_y + 38, _rgb("#495057"), top_depth=12, studs=5)
    wall_x = int(w * 0.87)
    _draw_stud_block(draw, wall_x, floor_y - 118, wall_x + 42, floor_y, _rgb("#FF6B6B"), top_depth=12, studs=1)

    # Motion progress: accelerates down ramp, blasts across flat, slams/stops at wall
    ramp_u = window(t, 0.0, 0.45)
    flat_u = window(t, 0.45, 0.78)
    hit_u = window(t, 0.78, 1.0)
    scale = 0.9 if vertical else 1.0

    shake_dx = shake_dy = 0
    if t < 0.45:
        u = ramp_u * ramp_u
        hx = ramp_x0 + (ramp_x1 - ramp_x0) * u
        hy = top_plat_y + (floor_y - top_plat_y) * u - 32 * scale
        speed_val = 12 + u * 64
        tilt = 0.45
        expr = "happy"
        stage = "ACCELERATING"
    elif t < 0.78:
        hx = ramp_x1 + (wall_x - 24 - ramp_x1) * flat_u
        hy = floor_y - 38 * scale
        speed_val = 76 + flat_u * 14
        tilt = 0.34
        expr = "shock"
        stage = "MAX MOMENTUM"
    else:
        recoil = math.sin(min(1.0, hit_u * 2.5) * math.pi) * 26.0
        hx = wall_x - 28 - recoil
        hy = floor_y - 38 * scale - recoil * 0.35
        speed_val = max(0.0, 90.0 * (1.0 - ease_enter(min(1.0, hit_u * 3.0))))
        tilt = -0.35 * (1.0 - ease_enter(hit_u))
        expr = "oof"
        stage = "IMPACT!"
        decay = math.exp(-hit_u * 10.0)
        shake_dx = int(math.sin(hit_u * 60.0) * 10.0 * decay)
        shake_dy = int(math.cos(hit_u * 48.0) * 6.0 * decay)

    # Trailing speed streaks
    if 0.15 < t < 0.80:
        for k in range(5):
            ly = hy - 36 + k * 16
            slen = 35 + speed_val * 0.65
            draw.line([(hx - 24 - slen, ly), (hx - 20, ly)], fill=_rgb("#FFE066"), width=3)

    # Spark burst at wall impact
    if t >= 0.78:
        su = min(1.0, hit_u * 1.4)
        for ang in (-2.5, -2.0, -1.5, -1.1, 2.6, 2.1):
            sr = 18 + su * 78
            sx = wall_x + math.cos(ang) * sr
            sy = (floor_y - 46) + math.sin(ang) * sr
            draw.ellipse([sx - 6, sy - 6, sx + 6, sy + 6], fill=_rgb("#FFE066"))
        _draw_force_arrow(draw, wall_x - 10, hy - 30, wall_x - 95, hy - 30, _rgb("#FF6B6B"), "STOPPING FORCE", load_font_fn, width=5)

    _draw_blocky_avatar(
        draw,
        hx,
        hy,
        scale=scale,
        body_tilt=tilt,
        arm_swing=math.sin(t * 28.0) * 0.75,
        leg_swing=math.sin(t * 28.0) * 0.75,
        expression=expr,
        shirt_col=_rgb("#3BC9DB"),
        pants_col=_rgb("#2B3A67"),
    )

    _draw_hud(draw, w, content_top, "SPEED METER", f"{int(round(speed_val))} STUDS/S", load_font_fn, _rgb("#3BC9DB"))
    _draw_stage_pill(draw, w, content_top, stage, load_font_fn, _rgb("#FF6B6B") if t >= 0.78 else _rgb("#E8A23A"))
    return _apply_shake(img, shake_dx, shake_dy)


def render_roblox_physics_fail(
    img: Image.Image,
    theme: dict[str, str],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = True,
) -> Image.Image:
    """Obby tipping plank & lava kill-brick showing Center of Mass crossing the pivot edge."""
    draw = ImageDraw.Draw(img)
    _draw_sky_backdrop(img, draw, w, content_top, content_bottom, t, mood="lava")
    sh = content_bottom - content_top
    lava_y = content_top + int(sh * 0.84)
    pivot_x = int(w * 0.50)
    pivot_y = content_top + int(sh * 0.62)

    # Lava kill-brick pool at bottom
    pulse = 0.5 + 0.5 * math.sin(t * 14.0)
    lava_col = _mix(_rgb("#E03131"), _rgb("#FF922B"), pulse)
    _draw_stud_block(draw, 0, lava_y, w, content_bottom, lava_col, top_depth=10, studs=7)

    # Central pivot fulcrum block
    _draw_stud_block(draw, pivot_x - 36, pivot_y, pivot_x + 36, lava_y, _rgb("#5C6B73"), top_depth=12, studs=2)

    # Plank angle rotates once avatar walks past the pivot
    walk_u = window(t, 0.0, 0.48)
    tip_u = window(t, 0.48, 0.82)
    fall_u = window(t, 0.82, 1.0)

    plank_ang = 0.0 if t < 0.48 else (0.58 * (tip_u * tip_u))
    plank_w = int(w * 0.72)
    plank_h = 22
    plank_col = _rgb("#E8A23A") if plank_ang < 0.1 else _rgb("#FF6B6B")
    _draw_block_part(draw, pivot_x, pivot_y - 10, plank_w, plank_h, plank_ang, plank_col)

    # Avatar walks left-to-right across pivot: stays BALANCED until t=0.45, then crosses edge!
    if t < 0.45:
        u_pre = t / 0.45
        local_x = -plank_w * 0.34 + plank_w * 0.32 * u_pre
    elif t < 0.68:
        u_mid = (t - 0.45) / 0.23
        local_x = -plank_w * 0.02 + plank_w * 0.28 * u_mid
    else:
        local_x = plank_w * 0.26 + (t - 0.68) * 140.0
    ca, sa = math.cos(plank_ang), math.sin(plank_ang)
    scale = 0.92 if vertical else 1.0
    foot_x = pivot_x + local_x * ca
    foot_y = (pivot_y - 20) + local_x * sa
    if t >= 0.82:
        foot_x += fall_u * 40.0
        foot_y += fall_u * fall_u * (lava_y - foot_y)

    hip_x = foot_x
    hip_y = foot_y - 38 * scale

    # Vertical dashed balance line from pivot
    draw.line([(pivot_x, content_top + 86), (pivot_x, pivot_y)], fill=_rgb("#FFE066"), width=2)
    f_tag = load_font_fn(14, bold=True)
    draw.text((pivot_x - 36, content_top + 66), "BALANCE EDGE", font=f_tag, fill=_rgb("#FFE066"))

    # Center of Mass diamond marker
    com_x, com_y = hip_x, hip_y - 18 * scale
    com_col = _rgb("#51CF66") if com_x <= pivot_x else _rgb("#FF6B6B")
    draw.polygon([(com_x, com_y - 12), (com_x + 12, com_y), (com_x, com_y + 12), (com_x - 12, com_y)], fill=com_col, outline=(17, 22, 29))

    if com_x > pivot_x:
        _draw_force_arrow(draw, com_x, com_y + 16, com_x, com_y + 92, _rgb("#FF6B6B"), "TORQUE!", load_font_fn, width=5)

    expr = "happy" if t < 0.48 else ("shock" if t < 0.82 else "oof")
    body_tilt = 0.08 if t < 0.48 else plank_ang * 1.4 + (0.6 if t >= 0.82 else 0.0)
    _draw_blocky_avatar(
        draw,
        hip_x,
        hip_y,
        scale=scale,
        body_tilt=body_tilt,
        arm_swing=0.9 if t >= 0.48 else math.sin(t * 20.0) * 0.45,
        leg_swing=0.45 if t >= 0.48 else math.sin(t * 20.0) * 0.5,
        expression=expr,
        shirt_col=_rgb("#FF6B6B"),
        pants_col=_rgb("#212529"),
    )

    # Floating comic "-100 OOF!" popup (vertically centered cleanly via textbbox)
    shake_dx = shake_dy = 0
    if t >= 0.78:
        pop = ease_pop(min(1.0, (t - 0.78) / 0.16))
        f_oof = load_font_fn(int(24 + 8 * pop), bold=True)
        txt = "-100 OOF!"
        bbox = draw.textbbox((0, 0), txt, font=f_oof)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad_x, pad_y = 16, 11
        bx0 = int(w * 0.62 - tw * 0.5 - pad_x)
        by0 = int(lava_y - 104 - (t - 0.78) * 86)
        bx1 = bx0 + tw + pad_x * 2
        by1 = by0 + th + pad_y * 2
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=10, fill=(17, 22, 29), outline=_rgb("#FF6B6B"), width=3)
        draw.text((bx0 + pad_x - bbox[0], by0 + pad_y - bbox[1]), txt, font=f_oof, fill=_rgb("#FF6B6B"))
        if t >= 0.88:
            decay = math.exp(-(t - 0.88) * 14.0)
            shake_dx = int(math.sin(t * 80.0) * 9.0 * decay)
            shake_dy = int(math.cos(t * 70.0) * 6.0 * decay)

    torque_pct = int(min(100, max(0, ((com_x - (pivot_x - 80)) / 180.0) * 100)))
    _draw_hud(draw, w, content_top, "TIPPING TORQUE", f"{torque_pct}%", load_font_fn, com_col)
    _draw_stage_pill(draw, w, content_top, "BALANCED" if com_x <= pivot_x else "TIPPING OVER!", load_font_fn, com_col)
    return _apply_shake(img, shake_dx, shake_dy)


def render_roblox_real_world_sim(
    img: Image.Image,
    theme: dict[str, str],
    items: list[dict[str, Any]],
    w: int,
    content_top: int,
    content_bottom: int,
    t: float,
    load_font_fn: Any,
    vertical: bool = True,
) -> Image.Image:
    """Studded sandbox chain-reaction blocks with avatar pushing the first trigger."""
    draw = ImageDraw.Draw(img)
    _draw_sky_backdrop(img, draw, w, content_top, content_bottom, t, mood="day")
    sh = content_bottom - content_top
    floor_y = content_top + int(sh * 0.74)

    _draw_stud_block(draw, int(w * 0.03), floor_y, int(w * 0.97), floor_y + 42, _rgb("#495057"), top_depth=14, studs=6)

    labels = items[:4] if len(items) >= 3 else [
        {"year": "1", "label": "Trigger"},
        {"year": "2", "label": "Force"},
        {"year": "3", "label": "Reaction"},
        {"year": "4", "label": "Result"},
    ]
    n = len(labels)
    palette = [_rgb("#4FA8A0"), _rgb("#E8A23A"), _rgb("#4B9BFF"), _rgb("#20C997")]

    # Avatar runs up and shoves block 1
    push_u = window(t, 0.0, 0.24)
    start_x = w * 0.10
    hit_x = w * 0.24
    ax = start_x + (hit_x - start_x) * ease_move(push_u)
    _draw_blocky_avatar(
        draw,
        ax,
        floor_y - 36,
        scale=0.88 if vertical else 0.98,
        body_tilt=0.22 if t < 0.28 else 0.0,
        arm_swing=0.85 if 0.18 < t < 0.36 else math.sin(push_u * math.pi * 2) * 0.5,
        leg_swing=math.sin(push_u * math.pi * 2) * 0.5,
        expression="happy",
    )

    block_area_x0 = w * 0.32
    block_area_x1 = w * 0.88
    step_w = (block_area_x1 - block_area_x0) / max(1, n - 1)
    f_num = load_font_fn(17, bold=True)
    f_lbl = load_font_fn(16, bold=True)

    active_count = 0
    for i, item in enumerate(labels):
        trigger_t = 0.22 + i * 0.17
        u = window(t, trigger_t, trigger_t + 0.18)
        if u > 0:
            active_count += 1
        tilt = 0.0 if u <= 0 else (0.72 * ease_enter(u) if i < n - 1 else 0.42 * ease_enter(u))
        bx = block_area_x0 + i * step_w
        bh = 104 if vertical else 120
        bw = 38
        # Pivot from bottom center
        cx = bx + math.sin(tilt) * bh * 0.5
        cy = floor_y - math.cos(tilt) * bh * 0.5
        col = palette[i % len(palette)]
        if u > 0:
            col = _mix(col, _rgb("#FFE066"), 0.28)
        _draw_block_part(draw, cx, cy, bw, bh, tilt, col)

        # Label pill above/below each domino block
        lbl = str(item.get("label", f"Step {i+1}"))[:12]
        step_tag = str(item.get("year") or i + 1)
        tw = draw.textbbox((0, 0), lbl, font=f_lbl)[2]
        draw.rounded_rectangle([bx - tw * 0.5 - 8, floor_y + 52, bx + tw * 0.5 + 8, floor_y + 82], radius=6, fill=(17, 22, 29), outline=col, width=2)
        draw.text((bx - tw * 0.5, floor_y + 57), lbl, font=f_lbl, fill=(242, 245, 248))
        nb = draw.textbbox((0, 0), step_tag[:2], font=f_num)
        ntw, nth = nb[2] - nb[0], nb[3] - nb[1]
        draw.text((cx - ntw * 0.5 - nb[0], cy - nth * 0.5 - nb[1]), step_tag[:2], font=f_num, fill=(17, 22, 29))

        # Energy spark jumping to next block
        if 0.0 < u < 0.9 and i < n - 1:
            nx = block_area_x0 + (i + 1) * step_w
            ex = bx + (nx - bx) * u
            ey = floor_y - bh * 0.72
            draw.ellipse([ex - 9, ey - 9, ex + 9, ey + 9], fill=_rgb("#FFE066"))

    # Green checkpoint burst on final block
    if t > 0.80:
        pu = (t - 0.80) / 0.20
        rx = block_area_x0 + (n - 1) * step_w + 30
        rr = 18 + pu * 48
        draw.ellipse([rx - rr, floor_y - 60 - rr, rx + rr, floor_y - 60 + rr], outline=_rgb("#20C997"), width=4)

    _draw_hud(draw, w, content_top, "CHAIN STAGE", f"{active_count} / {n}", load_font_fn, _rgb("#20C997"))
    _draw_stage_pill(draw, w, content_top, "SIM COMPLETE" if active_count == n else "RUNNING SIM", load_font_fn, _rgb("#20C997"))
    return img
