"""Generate the extension icons with Pillow (no external assets needed)."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "extension" / "icons"


def draw_icon(size: int) -> Image.Image:
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # rounded-square background
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.23), fill=(14, 19, 32, 255))
    # subtle inner border
    d.rounded_rectangle(
        [int(s * 0.03), int(s * 0.03), s - 1 - int(s * 0.03), s - 1 - int(s * 0.03)],
        radius=int(s * 0.21),
        outline=(44, 56, 80, 255),
        width=max(2, int(s * 0.012)),
    )
    # radar rings
    cx, cy = s * 0.5, s * 0.53
    for frac, alpha in ((0.36, 120), (0.23, 190), (0.10, 255)):
        r = s * frac
        d.ellipse(
            [cx - r, cy - r, cx + r, cy + r],
            outline=(61, 220, 151, alpha),
            width=max(2, int(s * 0.018)),
        )
    # sweep wedge (translucent green quarter)
    sweep = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sweep)
    radius = s * 0.40
    sd.pieslice([cx - radius, cy - radius, cx + radius, cy + radius], start=-78, end=-15, fill=(61, 220, 151, 60))
    img = Image.alpha_composite(img, sweep)
    d = ImageDraw.Draw(img)
    # sweep edge line
    angle = math.radians(-15)
    d.line([cx, cy, cx + radius * math.cos(angle), cy + radius * math.sin(angle)], fill=(61, 220, 151, 220), width=max(2, int(s * 0.016)))

    # bright target blip
    bx, by = cx + s * 0.22, cy - s * 0.22
    br = s * 0.065
    for k, alpha in ((2.3, 55), (1.6, 100)):
        rr = br * k
        d.ellipse([bx - rr, by - rr, bx + rr, by + rr], fill=(255, 176, 32, alpha))
    d.ellipse([bx - br, by - br, bx + br, by + br], fill=(255, 190, 70, 255))
    # small pink blip
    px, py, pr = cx - s * 0.24, cy + s * 0.18, s * 0.035
    d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(251, 114, 153, 255))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for size in (16, 32, 48, 128):
        draw_icon(size).save(OUT / f"icon{size}.png")
        print("wrote", OUT / f"icon{size}.png")


if __name__ == "__main__":
    main()

