"""Turn a black-and-white image into ESC/POS bytes (GS v 0 raster), which almost every
thermal receipt printer understands."""

from __future__ import annotations

from PIL import Image, ImageOps

ESC_INIT = b"\x1b@"  # ESC @  reset the printer
GS_CUT = b"\x1dVB\x00"  # GS V 66 0  feed to the cutter and cut (partial on most models)


def _feed(lines: int) -> bytes:
    return b"\x1bd" + bytes([max(0, min(lines, 255))])  # ESC d n  feed n lines


def raster(image: Image.Image, band_height: int = 256) -> bytes:
    """GS v 0 commands for the image, sent in bands so small printer buffers keep up.

    Black pixels print. The width is padded to a whole byte with white.
    """
    if band_height < 1:
        raise ValueError("band_height must be at least 1")
    img = image.convert("L")
    width_bytes = (img.width + 7) // 8
    if img.width % 8:
        padded = Image.new("L", (width_bytes * 8, img.height), 255)
        padded.paste(img, (0, 0))
        img = padded
    # In PIL mode "1" a set bit is white; invert first so a set bit means "print a dot"
    bits = ImageOps.invert(img).point(lambda v: 255 if v >= 128 else 0).convert("1")

    out = bytearray()
    for top in range(0, bits.height, band_height):
        band = bits.crop((0, top, bits.width, min(top + band_height, bits.height)))
        h = band.height
        out += b"\x1dv0\x00" + bytes([width_bytes & 0xFF, width_bytes >> 8, h & 0xFF, h >> 8])
        out += band.tobytes()
    return bytes(out)


def job(image: Image.Image, cut: bool = True, feed_lines: int = 4, band_height: int = 256) -> bytes:
    """A complete print job: reset, the image, a few blank lines, then an optional cut."""
    data = ESC_INIT + raster(image, band_height) + _feed(feed_lines)
    if cut:
        data += GS_CUT
    return data
