"""Draws examples/palm_logo.png, the sample logo used by the cafe receipt (original artwork).

It is line art on a transparent background: thin outlines print fast and sharp on thermal
paper, while big solid black areas are slow and use a lot of the print head's power.
Run it from this folder:  python make_logo.py
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT = HERE.parent / "src" / "rtlprint" / "fonts" / "NotoSans-Bold.ttf"
INK = (35, 90, 60, 255)  # a dark green: it prints black, and looks right on screen
S = 4  # draw 4x bigger, then shrink: smooth edges


def main() -> None:
    w, h = 300 * S, 300 * S
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([22 * S, 8 * S, 278 * S, 264 * S], outline=INK, width=9 * S)
    cx, cy, r = 150 * S, 140 * S, 100 * S
    d.line([(cx - r * 0.05, cy + r * 0.75), (cx + r * 0.05, cy - r * 0.1)], fill=INK, width=int(r * 0.13))
    for ang in (-165, -128, -90, -52, -15):
        a = math.radians(ang)
        tip = (cx + math.cos(a) * r * 0.78, cy - r * 0.1 + math.sin(a) * r * 0.58)
        mid = (cx + math.cos(a) * r * 0.35, cy - r * 0.1 + math.sin(a) * r * 0.42 - r * 0.15)
        d.line([(cx, cy - r * 0.1), mid, tip], fill=INK, width=int(r * 0.11), joint="curve")
    font = ImageFont.truetype(str(FONT), 36 * S)
    text = "PALM CAFE"
    d.text(((w - d.textlength(text, font=font)) / 2, 260 * S), text, font=font, fill=INK)
    im.resize((300, 300), Image.LANCZOS).save(HERE / "palm_logo.png", optimize=True)


if __name__ == "__main__":
    main()
