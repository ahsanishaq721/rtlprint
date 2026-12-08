"""Logos and pictures for receipts: turn any image into the black-and-white dots a thermal printer prints.

A thermal printer only prints black dots. A logo that looks fine on screen (colours, soft edges,
a transparent background) needs a few careful steps to print well. `prepare` does them in the
order that matters:

1. Open the image: a file path, a PIL image, bytes, a file object or a `data:image/png;base64,...` text.
2. Put a transparent background on WHITE. (Skipping this is the classic bug: a transparent PNG
   comes out as a black rectangle.)
3. Make it grey and stretch the contrast, so a pale logo still prints dark.
4. Resize to the exact number of printer dots it will be printed at. One picture pixel is one
   printer dot after this, so nothing is stretched later.
5. Only now turn greys into dots (dithering). Doing this before resizing would scale the dot
   pattern and turn it into mush.
"""

from __future__ import annotations

import base64
import binascii
import io
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

DITHERS = ("auto", "none", "floyd", "atkinson")
_FLAT_SHARE = 0.75  # when the 3 most common grey steps hold this share of the pixels, the logo is flat artwork
_MAX_PIXELS = 40_000_000


def open_image(source: Any) -> Image.Image:
    """Open whatever the developer has: path, PIL image, bytes, file object or data: text."""
    try:
        if isinstance(source, Image.Image):
            img = source.copy()
        elif isinstance(source, (bytes, bytearray)):
            img = Image.open(io.BytesIO(bytes(source)))
        elif isinstance(source, str) and source.startswith("data:"):
            head, _, body = source.partition(",")
            if ";base64" not in head or not body:
                raise ValueError("a data: logo must look like 'data:image/png;base64,....'")
            img = Image.open(io.BytesIO(base64.b64decode(body, validate=True)))
        elif isinstance(source, (str, Path)):
            path = Path(source)
            if not path.is_file():
                raise ValueError(f"logo file not found: {path}")
            img = Image.open(path)
        elif hasattr(source, "read"):
            img = Image.open(source)
        else:
            raise ValueError("a logo is a file path, a PIL image, bytes, a file object or a data: text")
        if img.width * img.height > _MAX_PIXELS:
            raise ValueError(f"the logo is {img.width}x{img.height} pixels: too big, shrink it first")
        img.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, binascii.Error) as e:
        hint = " (SVG is not supported: export it as a PNG first)" if str(source).lower().endswith(".svg") else ""
        raise ValueError(f"cannot read the logo as an image: {type(e).__name__}{hint}") from None
    if img.width < 1 or img.height < 1:
        raise ValueError("the logo image is empty")
    return img


def _to_grey_on_white(img: Image.Image) -> tuple[Image.Image, Image.Image | None]:
    """Grey picture with transparency laid on white, and the transparency itself (or None)."""
    alpha = None
    if "A" in img.getbands() or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        alpha = rgba.getchannel("A")
        base = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        base.alpha_composite(rgba)
        return base.convert("L"), alpha
    return img.convert("L"), None


def _is_flat(grey: Image.Image) -> bool:
    """Flat artwork (a logo with a few solid tones) or a picture with smooth shading?

    Grey levels are grouped in 16 steps; if the three most common steps hold most of the pixels,
    the picture is a few flat colours with soft edges, and it prints best as plain black and white."""
    hist = grey.histogram()
    steps = sorted((sum(hist[i : i + 16]) for i in range(0, 256, 16)), reverse=True)
    return sum(steps[:3]) / (grey.width * grey.height) >= _FLAT_SHARE


def _atkinson(grey: Image.Image) -> Image.Image:
    """Atkinson dithering (the classic Macintosh one): crisp, keeps contrast on small pictures, and
    pure black or white areas stay clean because it forgets a quarter of each error.

    Each pixel sends 1/8 of its error to six neighbours: two to the right, three on the next row and
    one two rows down. Rows are padded (one pixel left, two right) so the inner loop has no edge checks;
    errors that land in the padding are simply dropped."""
    w, h = grey.size
    data = grey.tobytes()

    def row(y: int) -> list[float]:
        if y >= h:
            return [0.0] * (w + 3)
        return [0.0, *map(float, data[y * w : (y + 1) * w]), 0.0, 0.0]

    out = bytearray(w * h)
    cur, n1, n2 = row(0), row(1), row(2)
    for y in range(h):
        base = y * w - 1
        for x in range(1, w + 1):
            old = cur[x]
            if old >= 128:
                out[base + x] = 255
                err = (old - 255.0) * 0.125
            else:
                err = old * 0.125
            if err:
                cur[x + 1] += err
                cur[x + 2] += err
                n1[x - 1] += err
                n1[x] += err
                n1[x + 1] += err
                n2[x] += err
        cur, n1, n2 = n1, n2, row(y + 3)
    return Image.frombytes("L", (w, h), bytes(out))


def prepare(source: Any, width: int, dither: str = "auto", invert: bool = False, max_height: int | None = None) -> Image.Image:
    """The logo as a grayscale picture exactly `width` dots wide: 255 where a dot prints, 0 elsewhere.

    max_height: refuse a logo that would print taller than this many dots. Checked from the
    picture's shape BEFORE resizing, so a thin, very tall picture never takes the memory."""
    if dither not in DITHERS:
        raise ValueError(f"dither must be one of {DITHERS}, not {dither!r}")
    if not isinstance(width, int) or width < 1:
        raise ValueError("logo width must be a whole number of dots")
    img = open_image(source)
    if max_height is not None:
        tall = max(1, round(img.height * width / img.width))
        if tall > max_height:
            raise ValueError(
                f"this logo would be {tall:,} dots long at {width} dots wide (about {tall / 8 / 1000:.1f} m of paper); "
                f"the limit is {max_height:,} dots. Crop it or use a smaller width."
            )
    grey, alpha = _to_grey_on_white(img)

    # A white logo on a transparent background vanishes when laid on white: print its shape instead.
    if alpha is not None and grey.getextrema()[0] >= 200 and alpha.getextrema()[1] > 0 and alpha.getextrema()[0] < 255:
        grey = ImageOps.invert(alpha)

    grey = ImageOps.autocontrast(grey, cutoff=1) if grey.getextrema()[0] != grey.getextrema()[1] else grey
    height = max(1, round(grey.height * width / grey.width))
    grey = grey.resize((width, height), Image.LANCZOS)

    mode = dither
    if mode == "auto":
        mode = "none" if _is_flat(grey) else "atkinson"
    if mode == "none":
        dots = grey.point(lambda v: 0 if v >= 128 else 255)
    elif mode == "floyd":
        dots = ImageOps.invert(grey.convert("1", dither=Image.FLOYDSTEINBERG).convert("L"))
    else:
        dots = ImageOps.invert(_atkinson(grey))
    if invert:
        dots = ImageOps.invert(dots)
    if not dots.getextrema()[1]:
        raise ValueError(
            "the logo has no dark pixels, so it would print as blank paper. "
            "Is it white on a dark background? Try invert=True."
        )
    return dots
