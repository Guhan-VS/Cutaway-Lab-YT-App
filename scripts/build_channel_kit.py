"""Generate complete YouTube branding kit for Cutaway Lab (Dark Slate & Amber palette).
Outputs exact YouTube-spec PNG assets into d:\YT\channel_kit\.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT_DIR = Path(__file__).resolve().parent.parent / "channel_kit"

BG = (17, 22, 29)          # #11161D
BG_DEEP = (11, 15, 20)     # #0B0F14
SURFACE = (24, 32, 42)     # #18202A
BORDER = (43, 55, 70)      # #2B3746
INK = (242, 245, 248)      # #F2F5F8
MUTED = (164, 178, 194)    # #A4B2C2
AMBER = (232, 162, 58)     # #E8A23A
TEAL = (79, 168, 160)      # #4FA8A0
CORAL = (217, 107, 82)     # #D96B52


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]
    )
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def add_vignette(img: Image.Image, strength: float = 0.42) -> Image.Image:
    w, h = img.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.55)
    ny = (yy - h * 0.5) / (h * 0.55)
    dist = np.sqrt(nx * nx + ny * ny)
    mask = np.clip(1.0 - strength * np.clip(dist - 0.25, 0.0, 1.35) ** 1.4, 0.50, 1.0)[:, :, None]
    arr = np.asarray(img, dtype=np.float32) * mask
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def composite_glow(base: Image.Image, glow: Image.Image, radius: int = 24, weight: float = 0.85) -> Image.Image:
    bloom = glow.filter(ImageFilter.GaussianBlur(radius=radius))
    a = np.asarray(base, dtype=np.float32)
    g = np.asarray(bloom, dtype=np.float32)
    return Image.fromarray(np.clip(a + g * weight, 0, 255).astype(np.uint8), mode="RGB")


def draw_cutaway_emblem(
    draw: ImageDraw.ImageDraw,
    gdraw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    transparent_bg: bool = False,
) -> None:
    """Signature Cutaway Lab emblem: outer precision ring + 3D layered sphere sliced open
    to reveal a glowing amber-coral cross-section core.
    """
    # Outer precision broken ring (teal)
    ro = r * 1.0
    lw_outer = max(4, int(r * 0.075))
    draw.arc([cx - ro, cy - ro, cx + ro, cy + ro], start=110, end=330, fill=TEAL, width=lw_outer)
    gdraw.arc([cx - ro, cy - ro, cx + ro, cy + ro], start=110, end=330, fill=TEAL, width=lw_outer + 4)

    # Secondary precision ticks on cutaway opening
    for deg in (-15, 22, 58, 92):
        rad = math.radians(deg)
        x1 = cx + math.cos(rad) * (ro * 0.90)
        y1 = cy + math.sin(rad) * (ro * 0.90)
        x2 = cx + math.cos(rad) * (ro * 1.02)
        y2 = cy + math.sin(rad) * (ro * 1.02)
        draw.line([(x1, y1), (x2, y2)], fill=AMBER, width=max(3, int(r * 0.035)))

    # Main 3D sphere shell (270-degree cutaway leaving top-right/right slice open!)
    rs = r * 0.76
    fill_shell = SURFACE if transparent_bg else (34, 46, 60)
    draw.pieslice([cx - rs, cy - rs, cx + rs, cy + rs], start=78, end=342, fill=fill_shell, outline=INK, width=max(3, int(r * 0.045)))

    # Middle cushion cutaway layer (amber-coral slice visible inside the wedge!)
    rm = r * 0.56
    draw.pieslice([cx - rm, cy - rm, cx + rm, cy + rm], start=342, end=78, fill=CORAL, outline=AMBER, width=max(2, int(r * 0.03)))
    gdraw.pieslice([cx - rm, cy - rm, cx + rm, cy + rm], start=342, end=78, fill=AMBER)

    # Inner glowing core (amber-white hot point)
    rc = r * 0.25
    draw.ellipse([cx - rc, cy - rc, cx + rc, cy + rc], fill=AMBER, outline=INK, width=max(2, int(r * 0.03)))
    gdraw.ellipse([cx - rc * 1.2, cy - rc * 1.2, cx + rc * 1.2, cy + rc * 1.2], fill=AMBER)

    rc2 = r * 0.11
    draw.ellipse([cx - rc2, cy - rc2, cx + rc2, cy + rc2], fill=(255, 245, 224))

    # Crisp rim highlight arc on top-left edge of sphere
    draw.arc([cx - rs * 0.90, cy - rs * 0.90, cx + rs * 0.90, cy + rs * 0.90], start=190, end=275, fill=INK, width=max(2, int(r * 0.03)))


def build_profile_icon() -> Path:
    # 2x supersampled for razor-sharp edges at 800x800
    s = 1600
    img = Image.new("RGB", (s, s), BG)
    glow = Image.new("RGB", (s, s), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    gdraw = ImageDraw.Draw(glow)

    # Subtle ambient circular backdrop
    draw.ellipse([s * 0.10, s * 0.10, s * 0.90, s * 0.90], fill=BG_DEEP, outline=BORDER, width=8)
    draw_cutaway_emblem(draw, gdraw, s / 2, s / 2, s * 0.34, transparent_bg=False)

    img = composite_glow(img, glow, radius=42, weight=0.72)
    img = add_vignette(img, strength=0.38)
    img = img.resize((800, 800), Image.Resampling.LANCZOS)
    out = OUT_DIR / "profile_800x800.png"
    img.save(out, "PNG", optimize=True)
    return out


def build_banner() -> Path:
    # Official YouTube Banner: 2560x1440 (safe zone centered: 1546x423 -> x: 507..2053, y: 508..931)
    w, h = 2560, 1440
    img = Image.new("RGB", (w, h), BG)
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    gdraw = ImageDraw.Draw(glow)

    # Subtle wide-screen atmospheric cutaway arcs framing the left and right edges (visible on TV/Desktop)
    for r, col, lw in [(620, BORDER, 4), (480, TEAL, 5), (340, AMBER, 4)]:
        draw.ellipse([180 - r, h // 2 - r, 180 + r, h // 2 + r], outline=col, width=lw)
        draw.ellipse([w - 180 - r, h // 2 - r, w - 180 + r, h // 2 + r], outline=col, width=lw)
    gdraw.ellipse([180 - 480, h // 2 - 480, 180 + 480, h // 2 + 480], outline=TEAL, width=8)
    gdraw.ellipse([w - 180 - 340, h // 2 - 340, w - 180 + 340, h // 2 + 340], outline=AMBER, width=8)

    # Floating micro particles on wings
    for k in range(28):
        ang = k * 0.72
        side_x = 340 if k % 2 == 0 else w - 340
        px = side_x + math.cos(ang) * (120 + (k % 5) * 70)
        py = h // 2 + math.sin(ang) * (210 + (k % 4) * 95)
        pr = 4 + (k % 4) * 3
        col = AMBER if k % 3 == 0 else (TEAL if k % 3 == 1 else CORAL)
        draw.ellipse([px - pr, py - pr, px + pr, py + pr], fill=col)

    # Center Safe-Zone composition (strictly inside x: 507..2053, y: 508..931)
    safe_panel_x0, safe_panel_y0 = 540, 524
    safe_panel_x1, safe_panel_y1 = 2020, 916
    draw.rounded_rectangle(
        [safe_panel_x0, safe_panel_y0, safe_panel_x1, safe_panel_y1],
        radius=28,
        fill=BG_DEEP,
        outline=BORDER,
        width=3,
    )
    # Amber accent edge bar inside left of safe band
    draw.rounded_rectangle([safe_panel_x0 + 26, safe_panel_y0 + 34, safe_panel_x0 + 36, safe_panel_y1 - 34], radius=5, fill=AMBER)

    # Signature cutaway emblem left side inside safe zone
    draw_cutaway_emblem(draw, gdraw, 742, h // 2, 134, transparent_bg=False)

    # Wordmark + concise tagline + schedule pill
    tx = 930
    f_brand = load_font(126, bold=True)
    f_sub = load_font(40, bold=True)
    f_meta = load_font(28, bold=False)

    draw.text((tx, 588), "CUTAWAY LAB", font=f_brand, fill=INK)
    draw.text((tx + 4, 740), "Curiosity  ·  Physics  ·  Anime Breakdowns", font=f_sub, fill=AMBER)
    draw.text((tx + 4, 808), "Animated 2D/3D-style cutaways  |  Long Explainers + Daily Shorts", font=f_meta, fill=MUTED)

    img = composite_glow(img, glow, radius=32, weight=0.65)
    img = add_vignette(img, strength=0.45)

    out = OUT_DIR / "banner_2560x1440.png"
    img.save(out, "PNG", optimize=True)
    return out


def build_watermark() -> Path:
    # 150x150 transparent PNG (upload to YouTube Studio -> Branding -> Video watermark)
    s = 600
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    glow = Image.new("RGB", (s, s), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    gdraw = ImageDraw.Draw(glow)

    draw.ellipse([30, 30, s - 30, s - 30], fill=(17, 22, 29, 232), outline=(43, 55, 70, 255), width=10)
    draw_cutaway_emblem(draw, gdraw, s / 2, s / 2, s * 0.34, transparent_bg=True)

    img = img.resize((150, 150), Image.Resampling.LANCZOS)
    out = OUT_DIR / "watermark_150x150.png"
    img.save(out, "PNG", optimize=True)
    return out


def build_thumbnail_reference() -> Path:
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), BG)
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    gdraw = ImageDraw.Draw(glow)

    draw_cutaway_emblem(draw, gdraw, 995, 360, 195, transparent_bg=False)
    draw.rectangle([72, 128, 178, 140], fill=AMBER)
    draw.text((72, 162), "CUTAWAY LAB", font=load_font(28, bold=True), fill=TEAL)
    draw.text((72, 214), "WHY IT", font=load_font(92, bold=True), fill=INK)
    draw.text((72, 312), "ACTUALLY", font=load_font(92, bold=True), fill=AMBER)
    draw.text((72, 410), "SNAPS", font=load_font(92, bold=True), fill=CORAL)
    draw.text((72, 540), "Slow-motion cutaway & physics breakdown", font=load_font(30, bold=False), fill=MUTED)
    draw.rectangle([0, h - 12, w, h], fill=AMBER)

    img = composite_glow(img, glow, radius=28, weight=0.68)
    img = add_vignette(img, strength=0.35)
    out = OUT_DIR / "thumbnail_style_1280x720.png"
    img.save(out, "PNG", optimize=True)
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p1 = build_profile_icon()
    p2 = build_banner()
    p3 = build_watermark()
    p4 = build_thumbnail_reference()
    for p in (p1, p2, p3, p4):
        print(f"CREATED: {p} ({p.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
