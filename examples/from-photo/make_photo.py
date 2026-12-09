"""Draws photo.jpg: a made-up phone photo of an old paper receipt. Run: python examples/from-photo/make_photo.py

There is no camera and no real shop here. The receipt text comes from truth.json (all made up) and is
drawn by RtlPrint, then made to look like a photo of old thermal paper on a table: ink that fades towards
the bottom, a crease, a coffee stain over the last digits of the VAT number, ink faded away on one amount,
a slightly turned and tilted view, shadow, soft focus, noise and JPEG compression. Everything is seeded,
so the same files give the same picture.

The photo is the INPUT of the "receipt from a photo" demo: an AI assistant looks at it and writes
reading.json. What the photo hides on purpose is listed under "hidden" in truth.json.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from rtlprint import from_dict

HERE = Path(__file__).resolve().parent
SEED = 11
CANVAS = (1200, 1700)
INK = (38, 38, 46)
PAPER = (240, 236, 226)


def old_receipt(truth: dict) -> dict:
    """The old cash register's receipt as an RtlPrint template: the 'before' of the demo."""
    width = [3.2, 1.1]
    lines: list[dict] = [
        {"title": truth["shop_ar"]},
        {"text": truth["shop_en"], "align": "center", "bold": True},
        {"text": truth["branch"], "align": "center", "scale": 0.9},
        {"text": "الرقم الضريبي / VAT No:", "align": "center", "scale": 0.9},
        {"text": truth["vat_number"], "align": "center"},
        {"divider": "dashed"},
        {"text": f"فاتورة رقم / Receipt No: {truth['receipt_no']}", "align": "start", "scale": 0.9},
        {"text": f"التاريخ / Date: {truth['date']} {truth['time']}", "align": "start", "scale": 0.9},
        {"text": f"الكاشير / Cashier: {truth['cashier']}", "align": "start", "scale": 0.9},
        {"divider": "dashed"},
    ]
    for item in truth["items"]:
        lines.append({"text": f"{item['name_ar']} / {item['name_en']}", "align": "start", "scale": 0.9})
        # quantity | unit price | amount, in separate cells: "2 x 6.50" in ONE cell prints as "x 6.50 2"
        # in a right-to-left line, because the Latin x starts a left-to-right run (see guide.md)
        lines.append({"row": [item["qty"], item["price"], item["amount"]], "widths": [1, 1.5, 1.5]})
    lines += [
        {"divider": "double"},
        {"row": ["المجموع / Subtotal", truth["subtotal"]], "widths": width},
        {"row": [f"الضريبة {truth['vat_rate']}% / VAT", truth["vat"]], "widths": width},
        {"total": ["الإجمالي / Total", truth["total"]]},
        {"row": ["المدفوع / Cash", truth["paid"]], "widths": width},
        {"row": ["الباقي / Change", truth["change"]], "widths": width},
        {"divider": "dashed"},
        {"text": "شكراً لتسوقكم", "align": "center"},
        {"text": "Thank you for shopping", "align": "center", "scale": 0.9},
    ]
    return {"paper": truth["paper"], "direction": "rtl", "line_spacing": 1.15, "lines": lines}


def _band(template: dict, index: int) -> tuple[int, int]:
    """Top and bottom row of one line in the finished receipt picture (a line is a block of rows)."""
    def height(n: int) -> int:
        return from_dict({**template, "lines": template["lines"][:n]}).image().height

    margin = round(from_dict({**template, "lines": template["lines"][:1]}).margin)
    return height(index) - margin, height(index + 1) - margin


def _ink_box(ink: Image.Image, top: int, bottom: int, left: int = 0, right: int | None = None):
    """Where the ink sits inside a band (and, if asked, only inside some columns)."""
    box = ink.crop((left, top, right or ink.width, bottom)).getbbox()
    if not box:
        raise ValueError("no ink in that band")
    return box[0] + left, box[1] + top, box[2] + left, box[3] + top


def _noise(size: tuple[int, int], rng: random.Random, spread: int) -> Image.Image:
    """Seeded grey noise around 128 (Pillow's own noise is not seeded, so the photo would change)."""
    data = bytes(128 + rng.randint(-spread, spread) for _ in range(size[0] * size[1]))
    return Image.frombytes("L", size, data)


def _blob(size: tuple[int, int], rng: random.Random, cx: float, cy: float, radius: float, wobble: float = 0.28) -> Image.Image:
    """A soft irregular spot (white on black), made of a few overlapping ellipses."""
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    for _ in range(9):
        r = radius * rng.uniform(0.55, 1.0)
        x, y = cx + rng.uniform(-wobble, wobble) * radius, cy + rng.uniform(-wobble, wobble) * radius
        d.ellipse((x - r, y - r * rng.uniform(0.7, 1.0), x + r, y + r * rng.uniform(0.7, 1.0)), fill=255)
    return mask.filter(ImageFilter.GaussianBlur(radius * 0.09))


def paper_sheet(truth: dict, rng: random.Random) -> tuple[Image.Image, Image.Image]:
    """The old receipt as a sheet of paper: (RGB picture, shape mask with torn top and bottom)."""
    template = old_receipt(truth)
    ink = ImageOps.invert(from_dict(template).image().convert("L"))  # 255 where there is ink
    w, h = ink.size
    side, edge = 26, 34
    size = (w + 2 * side, h + 2 * edge)

    vat_top, vat_bottom = _band(template, 4)          # the VAT number line
    # line index of item 3's quantity row: 10 header lines, then two lines per item (name, then qty x price + amount)
    row_top, row_bottom = _band(template, 10 + 2 * 2 + 1)

    # the thermal ink: strong at the top, paler towards the bottom, a little uneven
    strength = Image.linear_gradient("L").resize((1, h)).point(lambda v: int(236 - v * 0.20)).resize((w, h))
    uneven = _noise((w // 24 + 2, h // 24 + 2), rng, 26).resize((w, h), Image.BICUBIC)
    strength = ImageChops.multiply(strength, uneven.point(lambda v: min(255, 215 + v // 7)))

    # ink faded away on the amount of item 3 (left side, end of the row)
    x0, y0, x1, y1 = _ink_box(ink, row_top, row_bottom, 0, w // 3)
    pad = 10
    fade = _blob((w, h), rng, (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 + pad, wobble=0.12)
    fade = fade.point(lambda v: int(v * 0.97))
    keep = ImageChops.invert(fade).point(lambda v: 6 + v * 249 // 255)  # inside the spot only 2% of the ink is left
    strength = ImageChops.multiply(strength, keep)

    ink_alpha = ImageChops.multiply(ink, strength)
    ink_alpha = ink_alpha.filter(ImageFilter.GaussianBlur(0.6))  # thermal dots bleed a little

    sheet = Image.new("RGB", (w, h), PAPER)
    sheet = ImageChops.add(sheet, Image.merge("RGB", [_noise((w, h), rng, 5)] * 3), scale=1, offset=-128)
    sheet.paste(Image.new("RGB", (w, h), INK), (0, 0), ink_alpha)

    # a coffee stain over the end of the VAT number (digits close to the Arabic label side)
    vx0, vy0, vx1, vy1 = _ink_box(ink, vat_top, vat_bottom)
    # wide enough to hide about six of the fifteen digits, and to reach the lines above and below a little
    stain = _blob((w, h), rng, vx0 + (vx1 - vx0) * 0.60, (vy0 + vy1) / 2 + 3, (vx1 - vx0) * 0.20, wobble=0.18)
    stain = stain.filter(ImageFilter.GaussianBlur(2.5))
    tint = Image.new("RGB", (w, h), (134, 96, 58))
    rim = ImageChops.subtract(stain, stain.filter(ImageFilter.GaussianBlur(7)))  # a darker edge, like a dried ring
    sheet.paste(tint, (0, 0), stain.point(lambda v: int(v * 0.93)))
    sheet.paste(Image.new("RGB", (w, h), (96, 62, 34)), (0, 0), rim.point(lambda v: min(255, v * 3)))

    # a crease across the receipt, through the divider under the items (never through an amount)
    cy = sum(_band(template, 10 + 2 * len(truth["items"])))// 2  # the double divider under the items
    layer = Image.new("L", (w, h), 0)
    ImageDraw.Draw(layer).line((0, cy + 14, w, cy - 10), fill=255, width=3)
    shade = layer.filter(ImageFilter.GaussianBlur(1.6))
    light = ImageChops.offset(shade, 0, -3)
    sheet.paste(Image.new("RGB", (w, h), (255, 255, 250)), (0, 0), light.point(lambda v: v * 6 // 10))
    sheet.paste(Image.new("RGB", (w, h), (70, 60, 50)), (0, 0), shade.point(lambda v: v * 4 // 10))

    # the sheet with its margins
    full = Image.new("RGB", size, PAPER)
    full.paste(sheet, (side, edge))
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    top = [(x, int(rng.uniform(5, 14))) for x in range(0, size[0] + 1, 12)]
    bottom = [(x, size[1] - int(rng.uniform(5, 14))) for x in range(size[0], -1, -12)]
    d.polygon(top + bottom, fill=255)
    # light across the roll: a little darker at the sides, like a paper that bends
    across = Image.linear_gradient("L").rotate(90).resize(size).point(lambda v: int(255 - abs(v - 128) * 0.22))
    full = ImageChops.multiply(full, Image.merge("RGB", [across] * 3))
    # the paper is not flat: soft bright and dark bands along its length
    import math

    column = Image.new("L", (1, size[1]))
    column.putdata([int(246 + 9 * math.sin(y / 61.0 + 0.7) + 5 * math.sin(y / 23.0)) for y in range(size[1])])
    full = ImageChops.multiply(full, Image.merge("RGB", [column.resize(size)] * 3))
    return full, mask


def _coeffs(dst: list[tuple[float, float]], src: list[tuple[float, float]]) -> list[float]:
    """Pillow's PERSPECTIVE coefficients: for each output corner (dst) the input corner (src)."""
    rows, rhs = [], []
    for (X, Y), (x, y) in zip(dst, src):
        rows += [[X, Y, 1, 0, 0, 0, -x * X, -x * Y], [0, 0, 0, X, Y, 1, -y * X, -y * Y]]
        rhs += [x, y]
    n = 8  # Gauss-Jordan elimination, so no numpy is needed
    m = [r + [v] for r, v in zip(rows, rhs)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        m[c] = [v / m[c][c] for v in m[c]]
        for r in range(n):
            if r != c:
                m[r] = [a - m[r][c] * b for a, b in zip(m[r], m[c])]
    return [m[i][n] for i in range(n)]


def table(rng: random.Random) -> Image.Image:
    """A dark desk: a cloudy, slightly uneven surface with fine grain, as the background."""
    w, h = CANVAS
    cloud = _noise((9, 13), rng, 60).resize((w, h), Image.BICUBIC).point(lambda v: 62 + v // 5)
    img = Image.merge("RGB", [cloud.point(lambda v: v + 8), cloud.point(lambda v: v + 3), cloud])
    return ImageChops.add(img, Image.merge("RGB", [_noise((w, h), rng, 10)] * 3), scale=1, offset=-128)


def make_photo(truth: dict) -> Image.Image:
    rng = random.Random(SEED)
    sheet, mask = paper_sheet(truth, rng)
    w, h = CANVAS
    scale = min(1.7, 1560 / sheet.height)
    pw, ph = round(sheet.width * scale), round(sheet.height * scale)
    cx, cy = w / 2 + 6, h / 2 + 4
    # where the four corners of the sheet land in the photo: turned 5 degrees, wider at the bottom
    import math

    a = math.radians(5)
    corners = [(-pw / 2 * 0.94, -ph / 2), (pw / 2 * 0.94, -ph / 2), (pw / 2, ph / 2), (-pw / 2, ph / 2)]
    dst = [(cx + x * math.cos(a) - y * math.sin(a), cy + x * math.sin(a) + y * math.cos(a)) for x, y in corners]
    src = [(0, 0), (sheet.width, 0), (sheet.width, sheet.height), (0, sheet.height)]
    c = _coeffs(dst, src)
    warped = sheet.transform(CANVAS, Image.PERSPECTIVE, c, Image.BICUBIC, fillcolor=(0, 0, 0))
    shape = mask.transform(CANVAS, Image.PERSPECTIVE, c, Image.BICUBIC)

    photo = table(rng)
    shadow = shape.filter(ImageFilter.GaussianBlur(20)).point(lambda v: v * 6 // 10)
    shadow = ImageChops.offset(shadow, 16, 26)
    photo.paste(Image.new("RGB", CANVAS, (18, 12, 8)), (0, 0), shadow)
    photo.paste(warped, (0, 0), shape.filter(ImageFilter.GaussianBlur(0.7)))

    # room light from the top left, dark corners, soft focus, sensor noise
    light = Image.linear_gradient("L").resize(CANVAS).rotate(35, expand=False).point(lambda v: 205 + v // 6)
    photo = ImageChops.multiply(photo, Image.merge("RGB", [light] * 3)).point(lambda v: min(255, int(v * 1.12)))
    corner = Image.radial_gradient("L").resize(CANVAS).point(lambda v: 255 - v * 3 // 10)
    photo = ImageChops.multiply(photo, Image.merge("RGB", [corner] * 3)).point(lambda v: min(255, int(v * 1.2)))
    # a phone camera at arm's length: the picture is softer than the print and a bit grainy
    photo = photo.resize((round(w * 0.82), round(h * 0.82)), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6)).resize(CANVAS, Image.BICUBIC)
    photo = ImageChops.add(photo, Image.merge("RGB", [_noise(CANVAS, rng, 11)] * 3), scale=1, offset=-128)
    return photo


def fingerprint() -> str:
    """Changes when truth.json or this script changes: the test compares it with photo.jpg's comment."""
    data = (HERE / "truth.json").read_bytes() + Path(__file__).read_bytes()
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def main() -> None:
    truth = json.loads((HERE / "truth.json").read_text(encoding="utf-8"))
    photo = make_photo(truth)
    out = HERE / "photo.jpg"
    photo.save(out, "JPEG", quality=72, optimize=True, comment=f"made-up sample; source-sha256={fingerprint()}".encode("ascii"))
    print("wrote", out.relative_to(HERE.parent.parent), photo.size, f"{out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
