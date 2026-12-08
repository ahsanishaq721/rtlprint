"""The receipt builder: lines in, a black-and-white image and ESC/POS bytes out."""

from __future__ import annotations

import io
import warnings
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw

from . import _args, escpos, zatca
from . import logo as logomod
from . import qr as qrcode
from .text import Style, bundled, draw_line, shape_line, wrap

PAPER_DOTS = {"58mm": 384, "80mm": 576}
_DEFAULT_SIZE = {384: 22, 576: 26}
_ALIGNS = _args.ALIGNS
MIN_FONT_DOTS = 10  # smaller text is not readable on a 203 dpi thermal print (8 dots = 1 mm)
MAX_PIXELS = 40_000_000  # a receipt image bigger than this is a mistake (8 m of 80 mm paper), not a receipt
DOTS_PER_MM = 8  # 203 dpi, the common thermal print head; only used to say lengths in metres

# Characters that look right on screen but are the wrong code point on a receipt (a lesson from a real POS app).
_LOOKALIKES = {
    "\u20c0": "U+20C0 is the SOM SIGN (Kyrgyzstan). The Saudi riyal sign is U+20C1: write '\\u20c1'.",
}


class LookalikeWarning(UserWarning):
    """The text has a character that is easy to mistake for another one (like the riyal sign)."""


def _check_lookalikes(text: str) -> None:
    for ch, why in _LOOKALIKES.items():
        if ch in text:
            warnings.warn(why, LookalikeWarning, stacklevel=3)


def paper_width(paper: str | int) -> int:
    """'58mm', '80mm' (also '80 mm', '80MM') or a width in dots (96 to 2048)."""
    if isinstance(paper, bool) or paper is None:
        raise ValueError(f"unknown paper {paper!r}; use '58mm', '80mm' or a width in dots")
    if isinstance(paper, str):
        key = paper.replace(" ", "").lower()
        if key in PAPER_DOTS:
            return PAPER_DOTS[key]
        if not key.isdigit():
            raise ValueError(f"unknown paper {paper!r}; use '58mm', '80mm' or a width in dots{_args.suggest(key, PAPER_DOTS)}")
        paper = int(key)
    if isinstance(paper, float) and paper.is_integer():
        paper = int(paper)
    if not isinstance(paper, int):
        raise ValueError(f"unknown paper {paper!r}; use '58mm', '80mm' or a width in dots")
    if not 96 <= paper <= 2048:
        hint = f" (did you mean '{paper}mm'? A plain number is a width in dots)" if f"{paper}mm" in PAPER_DOTS else ""
        raise ValueError(f"paper width {paper} dots is out of range (96-2048){hint}")
    return paper


@dataclass
class _Block:
    height: int
    paint: Callable[[Image.Image, int], None]  # (ink layer, top y)


class Receipt:
    """Build a receipt line by line, then call .image(), .png() or .escpos().

    direction is the receipt's reading direction: "rtl" puts the start of every line
    and the first column on the right (Urdu, Arabic), "ltr" on the left.
    """

    def __init__(
        self,
        paper: str | int = "80mm",
        direction: str = "rtl",
        font_size: float | None = None,
        margin: int | None = None,
        line_spacing: float = 1.1,
        threshold: int = 100,
    ):
        direction = _args.choice(direction, "direction", ("rtl", "ltr"))
        self.width = paper_width(paper)
        self.rtl = direction == "rtl"
        self.margin = round(self.width * 0.02) if margin is None else _args.whole(margin, "margin", 0)
        if self.margin * 2 >= self.width - 32:
            raise ValueError(f"margin {self.margin} leaves no room for text on paper {self.width} dots wide")
        if font_size is None:
            self.font_size = float(_DEFAULT_SIZE.get(self.width, max(MIN_FONT_DOTS, round(self.width / 22))))
        else:
            self.font_size = _args.number(font_size, "font_size", MIN_FONT_DOTS, self._max_font)
        self.line_spacing = _args.number(line_spacing, "line_spacing", 0.8, 3)
        self.threshold = _args.whole(threshold, "threshold", 1, 255)
        self.max_length = MAX_PIXELS // self.width  # in dots
        self._items: list[Callable[[], _Block]] = []
        self._qrs: list[tuple[bytes, qrcode.Symbol]] = []  # what check() looks for

    # ---- building -------------------------------------------------------------

    def _style(self, bold: bool, scale: float) -> Style:
        weight = "Bold" if bold else "Regular"
        return Style(bundled(f"NotoNaskhArabic-{weight}"), bundled(f"NotoSans-{weight}"), self.font_size * scale)

    @property
    def _content_width(self) -> int:
        return self.width - 2 * self.margin

    @property
    def _max_font(self) -> float:
        return self._content_width / 2  # two letters per line is already a poster, not a receipt

    def _scale(self, scale: object) -> float:
        """Check a text scale now, at the call, so a bad one never reaches the drawing code."""
        s = _args.number(scale, "scale", lo=0)
        size = self.font_size * s
        lo, hi = MIN_FONT_DOTS / self.font_size, self._max_font / self.font_size
        if not MIN_FONT_DOTS <= size <= self._max_font:
            raise ValueError(
                f"scale {s:g} makes the text {size:.0f} dots tall; on this paper use a scale from "
                f"{lo:.2f} to {hi:.1f} (text from {MIN_FONT_DOTS} to {self._max_font:.0f} dots)"
            )
        return s

    def _length(self, dots: int, what: str) -> None:
        if dots > self.max_length:
            raise ValueError(
                f"{what} would be {dots:,} dots long (about {dots / DOTS_PER_MM / 1000:.1f} m of paper); "
                f"the limit on this paper is {self.max_length:,} dots. Split it into several receipts."
            )

    def _x(self, start: float, col_width: float, line_width: float, align: str) -> float:
        """Left x of a line placed in a column given by its distance from the start edge."""
        if align == "start":
            inner = 0.0
        elif align == "end":
            inner = col_width - line_width
        else:
            inner = (col_width - line_width) / 2
        if self.rtl:
            return self.margin + self._content_width - start - inner - line_width
        return self.margin + start + inner

    def _line_height(self, style: Style) -> tuple[int, float]:
        h = (style.ascent + style.descent) * self.line_spacing
        top_pad = (h - style.ascent - style.descent) / 2
        return int(round(h)), top_pad + style.ascent

    def text(self, text: str, align: str = "start", bold: bool = False, scale: float = 1.0) -> "Receipt":
        """A line of text, wrapped at the paper width. align: start, center or end."""
        align = _args.align(align, self.rtl)
        bold = _args.flag(bold, "bold")
        scale = self._scale(scale)
        text = _args.text(text, "text")
        _check_lookalikes(text)

        def build() -> _Block:
            style = self._style(bold, scale)
            lh, base = self._line_height(style)
            lines = [shape_line(t, style, self.rtl) for t in wrap(text, style, self.rtl, self._content_width)]

            def paint(ink: Image.Image, top: int) -> None:
                for i, line in enumerate(lines):
                    draw_line(ink, line, self._x(0, self._content_width, line.width, align), top + i * lh + base)

            return _Block(lh * len(lines), paint)

        self._items.append(build)
        return self

    def title(self, text: str, scale: float = 1.4) -> "Receipt":
        return self.text(text, align="center", bold=True, scale=scale)

    def row(self, *cells: object, bold: bool = False, scale: float = 1.0, widths: list[float] | None = None) -> "Receipt":
        """Columns on one line. The first cell starts at the start side and wraps; the last
        cell sits at the end side; cells in between are centred in their columns.

        With two cells the last column is as wide as its text. With three or more, widths
        gives each column's share of the line (default: half for the first, the rest equal).
        """
        if len(cells) < 2:
            raise ValueError("a row needs at least 2 cells; use text() for one")
        texts = [_args.text(c, f"row cell {i + 1}") for i, c in enumerate(cells)]
        for t in texts:
            _check_lookalikes(t)
        bold = _args.flag(bold, "bold")
        scale = self._scale(scale)
        n = len(texts)
        if widths is not None:
            if isinstance(widths, (str, bytes)) or not hasattr(widths, "__len__") or len(widths) != n:
                raise ValueError(f"widths needs a list of {n} positive numbers, one per cell, like {[3] + [1] * (n - 1)}")
            ws = [_args.number(w, f"widths[{i}]") for i, w in enumerate(widths)]
            if any(w <= 0 for w in ws):
                raise ValueError(f"widths needs {n} positive numbers, not {list(widths)}")
            total = float(sum(ws))
            shares = [w / total for w in ws]
        elif n == 2:
            shares = None
        else:
            shares = [0.5] + [0.5 / (n - 1)] * (n - 1)

        def build() -> _Block:
            style = self._style(bold, scale)
            lh, base = self._line_height(style)
            cw = self._content_width
            gap = style.size * 0.6
            shaped_rest = [shape_line(t, style, self.rtl) for t in texts[1:]]
            if shares is None:
                end_w = shaped_rest[-1].width
                cols = [(0.0, max(cw - end_w - gap, cw * 0.3)), (cw - end_w, end_w)]
            else:
                cols, s = [], 0.0
                for sh in shares:
                    cols.append((s, sh * cw))
                    s += sh * cw
            first_lines = [shape_line(t, style, self.rtl) for t in wrap(texts[0], style, self.rtl, cols[0][1] - gap)]

            def paint(ink: Image.Image, top: int) -> None:
                for i, line in enumerate(first_lines):
                    draw_line(ink, line, self._x(cols[0][0], cols[0][1], line.width, "start"), top + i * lh + base)
                for k, line in enumerate(shaped_rest, start=1):
                    align = "end" if k == n - 1 else "center"
                    draw_line(ink, line, self._x(cols[k][0], cols[k][1], line.width, align), top + base)

            return _Block(lh * len(first_lines), paint)

        self._items.append(build)
        return self

    def total(self, label: str, amount: object) -> "Receipt":
        return self.row(label, amount, bold=True, scale=1.15)

    def qr(
        self,
        data: str | bytes,
        align: str = "center",
        size: int | None = None,
        error: str | None = None,
    ) -> "Receipt":
        """A QR code (a link, an order number, any text) drawn as a bitmap, so it prints on every printer.

        The size is chosen for you: as big as fits this paper, in whole dots per square so the
        edges stay sharp. size sets the width you want in dots; error is "L", "M", "Q" or "H"
        (default "M", lowered to "L" only when that keeps the squares big enough to scan).
        A QRTooSmallWarning means the data is too much for this paper to scan reliably.
        The QR text is data, not a line of the receipt: it is never shaped or reversed.
        """
        align = _args.align(align, self.rtl)
        if size is not None:
            size = _args.whole(size, "size", 1)
        symbol = qrcode.build(data, self.width, size=size, error=error)  # fails here, at your call, not later
        pad = symbol.scale * qrcode.QUIET_MODULES

        def build() -> _Block:
            picture = symbol.image()

            def paint(ink: Image.Image, top: int) -> None:
                x = int(round(self._x(0, self._content_width, symbol.size, align)))
                ink.paste(picture, (x, top + pad))

            return _Block(symbol.size + 2 * pad, paint)

        self._items.append(build)
        self._qrs.append((data if isinstance(data, bytes) else data.encode("utf-8"), symbol))
        return self

    def _logo_width(self, width: int | str | None) -> int:
        cw = self._content_width
        if width is None:
            return max(8, round(cw * 0.5))
        if isinstance(width, str):  # "50" is refused on purpose: 50 dots or 50%? The caller must say.
            text = width.strip()
            try:
                percent = float(text[:-1]) if text.endswith("%") else None
            except ValueError:
                percent = None
            if percent is None or not 0 < percent <= 100:
                raise ValueError(f"logo width must be dots (like 200) or a percentage from 1% to 100% (like '60%'), not {width!r}")
            return max(8, round(cw * percent / 100))
        if isinstance(width, float) and width.is_integer():
            width = int(width)
        if isinstance(width, bool) or not isinstance(width, int):
            raise ValueError(f"logo width must be dots (like 200) or a percentage (like '60%'), not {width!r}")
        if not 8 <= width <= cw:
            raise ValueError(f"logo width {width} dots must be between 8 and {cw}, the printable width of this paper")
        return width

    def logo(
        self,
        source: object,
        width: int | str | None = None,
        align: str = "center",
        dither: str = "auto",
        invert: bool = False,
    ) -> "Receipt":
        """A logo or picture, turned into the black dots a thermal printer prints.

        source: a file path, a PIL image, bytes, a file object, or 'data:image/png;base64,...' text.
        width: dots (200) or a share of the printable width ('60%'); default half the width.
        align: start, center or end. invert: print white-on-black instead of black-on-white.
        dither: how greys become dots. "auto" (default) prints flat artwork as crisp black and white
        and shades photos with dots; or choose "none", "floyd" or "atkinson".

        Transparent backgrounds print as white paper (a white-on-transparent logo prints its shape),
        and the picture is resized to the exact dot width before any dots are made, so it prints sharp.
        A logo that would print as blank paper raises an error at this call, not on the printer.
        """
        align = _args.align(align, self.rtl)
        invert = _args.flag(invert, "invert")
        dither = _args.choice(dither, "dither", logomod.DITHERS)
        pad = int(round(self.font_size * 0.4))
        picture = logomod.prepare(
            source, self._logo_width(width), dither=dither, invert=invert, max_height=self.max_length - 2 * pad
        )

        def build() -> _Block:
            def paint(ink: Image.Image, top: int) -> None:
                x = int(round(self._x(0, self._content_width, picture.width, align)))
                ink.paste(picture, (x, top + pad))

            return _Block(picture.height + 2 * pad, paint)

        self._items.append(build)
        return self

    def zatca_qr(
        self,
        seller: str,
        vat_number: str | int,
        timestamp: str | datetime,
        total: object,
        vat: object,
        *,
        align: str = "center",
        size: int | None = None,
        error: str | None = None,
        **signed: object,
    ) -> "Receipt":
        """The QR code of a Saudi (ZATCA) e-invoice: seller, VAT number, time, total and VAT.

        A helper, not a certification: it packs the fields the way the ZATCA specification
        describes (see rtlprint.zatca). For phase 2 pass invoice_hash, signature, public_key and
        (simplified invoices) ca_signature from your own signing step.
        """
        payload = zatca.encode(seller, vat_number, timestamp, total, vat, **signed)  # type: ignore[arg-type]
        return self.qr(payload, align=align, size=size, error=error)

    def divider(self, style: str = "dashed") -> "Receipt":
        style = _args.choice(style, "divider style", ("dashed", "solid", "double"))

        def build() -> _Block:
            h = int(round(self.font_size * 0.8))

            def paint(ink: Image.Image, top: int) -> None:
                d = ImageDraw.Draw(ink)
                x0, x1 = self.margin, self.width - self.margin
                ys = [top + h // 2 - 3, top + h // 2 + 2] if style == "double" else [top + h // 2]
                for y in ys:
                    if style == "dashed":
                        for x in range(x0, x1, 14):
                            d.rectangle([x, y - 1, min(x + 7, x1 - 1), y], fill=255)
                    else:
                        d.rectangle([x0, y - 1, x1 - 1, y], fill=255)

            return _Block(h, paint)

        self._items.append(build)
        return self

    def space(self, px: int | None = None) -> "Receipt":
        h = int(self.font_size * 0.6) if px is None else _args.whole(px, "space", 0)
        self._length(h, "this space")
        self._items.append(lambda: _Block(h, lambda ink, top: None))
        return self

    # ---- output ---------------------------------------------------------------

    def check(self):
        """Will the QR codes on this receipt still scan after a thermal print? Returns a report:
        print(report) tells you, report.ok is False only when a code is RISKY.
        Needs a QR reader: pip install "rtlprint[check]". A simulation, not a real printer."""
        from . import check as _check

        return _check.run(self)

    def image(self) -> Image.Image:
        """The receipt as a 1-bit image (mode '1'), exactly the paper width."""
        if not self._items:
            raise ValueError("the receipt is empty: add at least one line")
        blocks = [build() for build in self._items]
        pad = self.margin
        height = pad * 2 + sum(b.height for b in blocks)
        self._length(height, "the receipt")  # checked before any memory is taken for the picture
        ink = Image.new("L", (self.width, height), 0)
        y = pad
        for b in blocks:
            b.paint(ink, y)
            y += b.height
        t = self.threshold
        return ink.point(lambda v: 0 if v >= t else 255).convert("1")

    def png(self, path: str | Path | None = None) -> bytes:
        buf = io.BytesIO()
        self.image().save(buf, format="PNG")
        data = buf.getvalue()
        if path is not None:
            Path(path).write_bytes(data)
        return data

    def escpos(self, cut: bool = True, feed_lines: int = 4) -> bytes:
        """Bytes for any ESC/POS printer: send them over USB, Bluetooth or TCP port 9100."""
        return escpos.job(self.image(), cut=cut, feed_lines=feed_lines)
