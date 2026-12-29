"""Build a tiled contact sheet PNG across every beat of a rendered MP4 for full-film review.
Implements the `explainer-video` skill's still-inspection discipline without needing bash/ffmpeg tile syntax.
"""

from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw


def build_contact_sheet(mp4_path: Path, out_png: Path, count: int = 8, cols: int = 4) -> Path:
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    probe = subprocess.run([exe, "-i", str(mp4_path)], capture_output=True, text=True)
    duration = 10.0
    for line in probe.stderr.splitlines():
        if "Duration:" in line:
            part = line.split("Duration:", 1)[1].split(",", 1)[0].strip()
            h, m, s = part.split(":")
            duration = int(h) * 3600 + int(m) * 60 + float(s)
            break

    tmp_dir = out_png.parent / "_cs_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    frames: list[tuple[float, Image.Image]] = []
    for i in range(count):
        t = (duration * (i + 0.5)) / count
        fp = tmp_dir / f"f_{i:02d}.png"
        subprocess.run(
            [exe, "-y", "-ss", f"{t:.2f}", "-i", str(mp4_path), "-frames:v", "1", str(fp)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if fp.exists():
            im = Image.open(fp).convert("RGB")
            im.thumbnail((420, 420), Image.Resampling.LANCZOS)
            frames.append((t, im))

    if not frames:
        raise RuntimeError(f"Could not extract frames from {mp4_path}")

    tw, th = frames[0][1].size
    rows = math.ceil(len(frames) / cols)
    pad = 12
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * (th + 24) + (rows + 1) * pad), (14, 18, 24))
    dr = ImageDraw.Draw(sheet)

    for idx, (ts, im) in enumerate(frames):
        r = idx // cols
        c = idx % cols
        x = pad + c * (tw + pad)
        y = pad + r * (th + 24 + pad)
        sheet.paste(im, (x, y))
        dr.text((x + 4, y + th + 4), f"{ts:.1f}s", fill=(232, 162, 58))

    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png, "PNG", optimize=True)

    for p in tmp_dir.glob("*.png"):
        p.unlink()
    tmp_dir.rmdir()
    return out_png


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python scripts/build_contact_sheet.py <input.mp4> <output.png> [count]")
        sys.exit(1)
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    out = build_contact_sheet(Path(sys.argv[1]), Path(sys.argv[2]), count=n)
    print(f"CONTACT_SHEET_OK: {out}")
