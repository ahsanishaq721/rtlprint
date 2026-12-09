"""Make the pictures in the README: python docs/make_images.py

Every receipt here is drawn by RtlPrint itself. The "without RtlPrint" side of before-after.png
draws the same text one letter at a time, left to right, with no shaping: that is what a basic
text engine does with Arabic. All shop names, VAT numbers and prices are made up.
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from rtlprint import Receipt, from_dict

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images"
FONTS = ROOT / "src" / "rtlprint" / "fonts"
RIYAL = "\u20c1"  # the new Saudi riyal sign

INK = (31, 35, 40)
GREY = (101, 109, 118)
LINE = (208, 215, 222)
BLUE = (9, 105, 218)
PALE_BLUE = (221, 244, 255)
RED = (207, 34, 46)
GREEN = (26, 127, 55)
WHITE = (255, 255, 255)


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"{name}.ttf"), size)


def framed(receipt: Image.Image, pad: int = 14) -> Image.Image:
    """A receipt on white with a thin grey frame, so it shows on a white page too."""
    img = receipt.convert("RGB")
    out = Image.new("RGB", (img.width + 2 * pad, img.height + 2 * pad), WHITE)
    out.paste(img, (pad, pad))
    ImageDraw.Draw(out).rectangle((0, 0, out.width - 1, out.height - 1), outline=LINE, width=2)
    return out


def save(img: Image.Image, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / name, optimize=True)
    print("wrote", (OUT / name).relative_to(ROOT), img.size)


# ---- the receipts -----------------------------------------------------------------------------

def cafe() -> Image.Image:
    data = json.loads((ROOT / "examples" / "cafe_ar_en.json").read_text(encoding="utf-8"))
    return from_dict(data, ROOT / "examples").image()


def bakery() -> Image.Image:
    w = [3, 1, 1.4]
    return (
        Receipt(paper="58mm", direction="rtl")
        .title("مخبز الريان")
        .text("Al Rayyan Bakery", align="center", bold=True)
        .text("فاتورة ضريبية مبسطة / Simplified Tax Invoice", align="center", scale=0.85)
        .text("الرقم الضريبي / VAT No: 300123456700003", align="center", scale=0.85)
        .text("التاريخ / Date: 2026-12-08 09:15", align="center", scale=0.85)
        .divider()
        .row("الصنف / Item", "الكمية", "المبلغ", bold=True, widths=w)
        .row("خبز / Bread", 2, "4.00", widths=w)
        .row("كرواسون / Croissant", 1, "6.50", widths=w)
        .row("لبن / Laban", 1, "3.50", widths=w)
        .divider()
        .row("قبل الضريبة / Subtotal", f"12.17 {RIYAL}")
        .row("ضريبة القيمة المضافة 15% / VAT", f"1.83 {RIYAL}")
        .divider("double")
        .total("الإجمالي / Total", f"14.00 {RIYAL}")
        .zatca_qr("مخبز الريان", "300123456700003", "2026-12-08T06:15:00Z", total="14.00", vat="1.83")
        .text("شكراً لزيارتكم / Thank you", align="center")
        .image()
    )


def urdu() -> Image.Image:
    w = [3, 1, 1.4]
    return (
        Receipt(paper="58mm", direction="rtl")
        .title("چائے خانہ")
        .text("Chai Khana, Lahore", align="center", bold=True)
        .divider()
        .row("چیز / Item", "تعداد", "رقم", bold=True, widths=w)
        .row("دودھ پتی / Milk tea", 2, "120", widths=w)
        .row("سموسہ / Samosa", 3, "150", widths=w)
        .row("پراٹھا / Paratha", 1, "80", widths=w)
        .divider("double")
        .total("کل رقم / Total", "Rs 350")
        .qr("https://example.com/menu")
        .text("شکریہ / Thank you", align="center")
        .image()
    )


# ---- before and after ---------------------------------------------------------------------------

BEFORE_AFTER_LINES = [
    ("title", "مقهى النخلة"),
    ("row", ("قهوة عربية / Arabic coffee", "30.00")),
    ("row", ("ضريبة 15% / VAT", "4.50")),
    ("total", ("الإجمالي / Total", "34.50")),
]


def is_arabic(ch: str) -> bool:
    return "\u0600" <= ch <= "\u06ff" or "\ufb50" <= ch <= "\ufeff"


def naive_text(draw: ImageDraw.ImageDraw, text: str, right: int, y: int, size: int) -> None:
    """Draw text the way a basic engine does: one letter at a time, left to right, no joining.
    Placed against the right edge, like an Arabic line."""
    ar, la = font("NotoNaskhArabic-Regular", size), font("NotoSans-Regular", size)
    widths = [(ar if is_arabic(c) else la).getlength(c) for c in text]
    x = right - sum(widths)
    for c, cw in zip(text, widths):
        draw.text((x, y), c, font=ar if is_arabic(c) else la, fill=(0, 0, 0))
        x += cw


def naive_receipt(width: int, size: int) -> Image.Image:
    img = Image.new("RGB", (width, 220), WHITE)
    d = ImageDraw.Draw(img)
    m, y = 10, 6
    for kind, value in BEFORE_AFTER_LINES:
        s = round(size * (1.4 if kind == "title" else 1.15 if kind == "total" else 1))
        if kind == "title":
            text_w = sum((font("NotoNaskhArabic-Regular", s) if is_arabic(c) else font("NotoSans-Regular", s)).getlength(c)
                         for c in value)
            naive_text(d, value, int((width + text_w) / 2), y, s)
        else:
            label, amount = value
            naive_text(d, label, width - m, y, s)
            d.text((m, y), amount, font=font("NotoSans-Regular", s), fill=(0, 0, 0))
        y += int(s * 1.7)
    return img.crop((0, 0, width, y + 6))


def rtlprint_receipt() -> Image.Image:
    r = Receipt(paper="58mm", direction="rtl")
    for kind, value in BEFORE_AFTER_LINES:
        if kind == "title":
            r.title(value)
        else:
            getattr(r, kind)(*value)
    return r.image().convert("RGB")


def before_after() -> Image.Image:
    good = rtlprint_receipt()
    bad = naive_receipt(good.width, round(Receipt(paper="58mm").font_size))
    head = font("NotoSans-Bold", 30)
    note = font("NotoSans-Regular", 21)
    gap, pad = 70, 40
    panel_h = max(good.height, bad.height) + 40
    w = pad * 2 + good.width * 2 + 40 * 2 + gap
    h = 70 + panel_h + 120
    img = Image.new("RGB", (w, h), WHITE)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=18, outline=LINE, width=2)
    sides = [
        (bad, "Without RtlPrint", RED, ["Letters don't join.", "Words run backwards."]),
        (good, "With RtlPrint", GREEN, ["Letters join, lines read right to left,", "numbers stay readable."]),
    ]
    x = pad
    for pic, title, colour, lines in sides:
        pw = pic.width + 40
        d.text((x, 26), title, font=head, fill=colour)
        top = 76
        d.rounded_rectangle((x, top, x + pw, top + panel_h), radius=10, outline=LINE, width=2, fill=WHITE)
        img.paste(pic, (x + 20, top + 20))
        ty = top + panel_h + 16
        for line in lines:
            d.text((x, ty), line, font=note, fill=GREY)
            ty += 30
        x += pw + gap
    return img


# ---- how it works -------------------------------------------------------------------------------

def box(d, xy, title, sub=None, fill=WHITE, outline=LINE, title_font=None, sub_font=None):
    d.rounded_rectangle(xy, radius=16, fill=fill, outline=outline, width=3)
    x0, y0, x1, y1 = xy
    tf, sf = title_font, sub_font
    th = tf.size
    total = th + (sf.size + 10 if sub else 0)
    y = (y0 + y1) / 2 - total / 2 - 4
    d.text(((x0 + x1) / 2, y), title, font=tf, fill=INK, anchor="mt")
    if sub:
        d.text(((x0 + x1) / 2, y + th + 10), sub, font=sf, fill=GREY, anchor="mt")


def arrow(d, x0, y0, x1, y1):
    d.line((x0, y0, x1 - 14, y1), fill=GREY, width=4)
    d.polygon([(x1, y1), (x1 - 18, y1 - 10), (x1 - 18, y1 + 10)], fill=GREY)


def how_it_works() -> Image.Image:
    w, h = 1800, 640
    img = Image.new("RGB", (w, h), WHITE)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=22, outline=LINE, width=2)
    big, mid, small = font("NotoSans-Bold", 34), font("NotoSans-Bold", 30), font("NotoSans-Regular", 24)
    label = font("NotoSans-Bold", 24)

    d.text((60, 40), "YOU GIVE IT", font=label, fill=GREY)
    d.text((1360, 40), "YOU GET", font=label, fill=GREY)

    inputs = [("Python code", "r.row(...), r.total(...)"), ("A JSON template", "from any language, n8n"),
              ("Your AI assistant", "through the MCP server")]
    for i, (t, s) in enumerate(inputs):
        y = 100 + i * 170
        box(d, (60, y, 460, y + 130), t, s, title_font=mid, sub_font=small)
        arrow(d, 460, y + 65, 610, 320)

    d.rounded_rectangle((610, 90, 1210, 560), radius=22, fill=PALE_BLUE, outline=BLUE, width=4)
    d.text((910, 125), "RtlPrint", font=font("NotoSans-Bold", 44), fill=BLUE, anchor="mt")
    steps = ["joins the Arabic letters", "puts each line in reading order", "lays it out at your paper width",
             "draws black and white dots"]
    for i, s in enumerate(steps):
        y = 220 + i * 78
        d.ellipse((660, y - 4, 708, y + 44), fill=BLUE)
        d.text((684, y + 20), str(i + 1), font=font("NotoSans-Bold", 26), fill=WHITE, anchor="mm")
        d.text((730, y + 2), s, font=font("NotoSans-Regular", 29), fill=INK)

    outputs = [("receipt.png", "look at it on screen"), ("ESC/POS bytes", "send to your receipt printer")]
    for i, (t, s) in enumerate(outputs):
        y = 150 + i * 210
        arrow(d, 1210, 320, 1360, y + 70)
        box(d, (1360, y, 1740, y + 140), t, s, title_font=big, sub_font=small)
    return img


# ---- receipt from words (the demo in examples/from-words) ---------------------------------------

def put_text(img: Image.Image, text: str, x: int, y: int, size: int, fill, bold: bool = False) -> None:
    """Draw text that may mix English and Arabic, joined and in the right order, with soft edges."""
    from rtlprint.text import Style, bundled, draw_line, shape_line

    style = Style(bundled("NotoNaskhArabic-Bold" if bold else "NotoNaskhArabic-Regular"),
                  bundled("NotoSans-Bold" if bold else "NotoSans-Regular"), size)
    line = shape_line(text, style, base_rtl=False)
    ink = Image.new("L", img.size, 0)
    draw_line(ink, line, x, y + size)
    img.paste(Image.new("RGB", img.size, fill), (0, 0), ink)


def from_words() -> Image.Image:
    """The shop owner's words on the left, the receipt the assistant made from them on the right."""
    from rtlprint.text import Style, bundled, wrap

    brief = (ROOT / "examples" / "from-words" / "brief.md").read_text(encoding="utf-8").strip().splitlines()
    receipt = framed(from_dict(json.loads((ROOT / "examples" / "from-words" / "receipt.json").read_text(
        encoding="utf-8")), ROOT / "examples" / "from-words").image())
    receipt = receipt.resize((round(receipt.width * 0.72), round(receipt.height * 0.72)), Image.LANCZOS)

    size, lead = 25, 38
    style = Style(bundled("NotoNaskhArabic-Regular"), bundled("NotoSans-Regular"), size)
    card_w, pad = 640, 34
    rows: list[tuple[int, str]] = []  # (indent in pixels, text)
    for raw in brief:
        if not raw.strip():
            rows.append((0, ""))
            continue
        depth = (len(raw) - len(raw.lstrip(" "))) // 2
        text = raw.strip()
        bullet = text.startswith("- ")
        text = text[2:] if bullet else text
        indent = depth * 34 + (26 if bullet else 0)
        for i, part in enumerate(wrap(text, style, False, card_w - 2 * pad - indent)):
            rows.append((indent, ("• " + part) if (bullet and i == 0) else part))
    text_h = len(rows) * lead
    body_top = 150
    card_h = body_top + text_h + pad
    h = max(card_h, receipt.height) + 2 * 40
    w = 40 + card_w + 250 + receipt.width + 40
    img = Image.new("RGB", (w, h), WHITE)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=18, outline=LINE, width=2)

    top = (h - card_h) // 2
    d.rounded_rectangle((40, top, 40 + card_w, top + card_h), radius=14, fill=(246, 248, 250), outline=LINE, width=2)
    d.text((40 + pad, top + 26), "THE SHOP OWNER SAYS", font=font("NotoSans-Bold", 22), fill=GREY)
    d.text((40 + pad, top + 62), "examples/from-words/brief.md", font=font("NotoSans-Regular", 21), fill=GREY)
    y = top + body_top - 36
    for indent, part in rows:
        if part:
            put_text(img, part, 40 + pad + indent, y, size, INK)
        y += lead

    ax0, ax1, ay = 40 + card_w + 24, 40 + card_w + 226, h // 2
    arrow(d, ax0, ay, ax1, ay)
    d.text(((ax0 + ax1) // 2, ay - 56), "RtlPrint", font=font("NotoSans-Bold", 26), fill=BLUE, anchor="mm")
    d.text(((ax0 + ax1) // 2, ay - 28), "MCP server", font=font("NotoSans-Bold", 26), fill=BLUE, anchor="mm")
    d.text(((ax0 + ax1) // 2, ay + 40), "errors fixed,", font=font("NotoSans-Regular", 21), fill=GREY, anchor="mm")
    d.text(((ax0 + ax1) // 2, ay + 66), "QR checked", font=font("NotoSans-Regular", 21), fill=GREY, anchor="mm")

    img.paste(receipt, (w - 40 - receipt.width, (h - receipt.height) // 2))
    return img


def stamped_receipt_png() -> None:
    """examples/from-words/receipt.png: the receipt the template draws, marked with the template's
    fingerprint so a test can tell when the picture is out of date (a one-word edit moves too few
    pixels for a pixel comparison to notice)."""
    from PIL.PngImagePlugin import PngInfo

    data = json.loads((ROOT / "examples" / "from-words" / "receipt.json").read_text(encoding="utf-8"))
    info = PngInfo()
    info.add_text("template-sha256", template_fingerprint(data))
    path = ROOT / "examples" / "from-words" / "receipt.png"
    from_dict(data, path.parent).image().save(path, pnginfo=info, optimize=True)
    print("wrote", path.relative_to(ROOT))


def template_fingerprint(data: dict) -> str:
    """The same for any line endings or spacing in the JSON file."""
    import hashlib

    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()


# ---- social preview (upload it by hand: Settings > Social preview) -----------------------------

def social_preview(cafe_img: Image.Image) -> Image.Image:
    w, h = 1280, 640
    img = Image.new("RGB", (w, h), (246, 248, 250))
    d = ImageDraw.Draw(img)
    d.text((80, 170), "RtlPrint", font=font("NotoSans-Bold", 110), fill=INK)
    d.text((84, 320), "Arabic + English receipts", font=font("NotoSans-Regular", 46), fill=INK)
    d.text((84, 380), "for thermal printers", font=font("NotoSans-Regular", 46), fill=INK)
    d.text((84, 470), "Python  ·  MCP server  ·  Agent skill", font=font("NotoSans-Regular", 30), fill=GREY)
    r = framed(cafe_img).resize((int(cafe_img.width * 0.78) + 22, int(cafe_img.height * 0.78) + 22), Image.LANCZOS)
    img.paste(r, (w - r.width - 70, 60))
    d.rectangle((0, h - 12, w, h), fill=BLUE)
    return img


if __name__ == "__main__":
    c = cafe()
    save(before_after(), "before-after.png")
    save(how_it_works(), "how-it-works.png")
    save(framed(c), "receipt-cafe-80mm.png")
    save(framed(bakery()), "receipt-bakery-58mm.png")
    save(framed(urdu()), "receipt-urdu-58mm.png")
    stamped_receipt_png()
    save(from_words(), "demo-from-words.png")
    save(social_preview(c), "social-preview.png")
