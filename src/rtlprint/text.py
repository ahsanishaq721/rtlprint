"""Fonts, shaping (HarfBuzz) and glyph drawing (FreeType) for one line of text."""

from __future__ import annotations

import unicodedata
import warnings
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from pathlib import Path

import freetype
import uharfbuzz as hb
from PIL import Image, ImageChops

from .bidi import visual_runs

FONT_DIR = Path(str(files("rtlprint") / "fonts"))

# Characters that must stay with the letter before them when fonts are picked
_JOINERS = {"‌", "‍"}


class MissingGlyphWarning(UserWarning):
    """A character is in none of the receipt's fonts and was left out."""


class Font:
    """One font file, opened for both HarfBuzz (shaping) and FreeType (drawing)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.is_file():
            raise FileNotFoundError(f"font file not found: {self.path}")
        data = self.path.read_bytes()
        self._hb_face = hb.Face(hb.Blob(data))
        self.hb_font = hb.Font(self._hb_face)
        self.upem = self._hb_face.upem
        self.ft = freetype.Face(str(self.path))
        ext = self.hb_font.get_font_extents("ltr")
        self.ascender = ext.ascender
        self.descender = ext.descender  # negative

    def has(self, ch: str) -> bool:
        return self.ft.get_char_index(ord(ch)) != 0

    def __repr__(self) -> str:
        return f"Font({self.path.name!r})"


@lru_cache(maxsize=None)
def bundled(name: str) -> Font:
    """A font shipped with the package, e.g. 'NotoNaskhArabic-Regular'."""
    return Font(FONT_DIR / f"{name}.ttf")


def _is_rtl_script(ch: str) -> bool:
    return unicodedata.bidirectional(ch) in ("R", "AL")


@dataclass
class Style:
    """Fonts and size for a piece of text. fonts[0] is for RTL script, fonts[1] for the rest."""

    rtl_font: Font
    ltr_font: Font
    size: float  # em size in pixels

    def chain(self, rtl_run: bool) -> tuple[Font, ...]:
        return (self.rtl_font, self.ltr_font) if rtl_run else (self.ltr_font, self.rtl_font)

    @property
    def ascent(self) -> float:
        return max(f.ascender * self.size / f.upem for f in (self.rtl_font, self.ltr_font))

    @property
    def descent(self) -> float:
        return max(-f.descender * self.size / f.upem for f in (self.rtl_font, self.ltr_font))


@dataclass
class _Glyph:
    font: Font
    gid: int
    x: float  # pixels from the line's left edge
    y: float  # pixels above the baseline


@dataclass
class ShapedLine:
    glyphs: list[_Glyph]
    width: float
    style: Style


def _font_segments(text: str, chain: tuple[Font, ...]) -> list[tuple[Font, str]]:
    """Split a run by font: each character goes to the first font in the chain that has it."""
    segs: list[tuple[Font, str]] = []
    for ch in text:
        cat = unicodedata.category(ch)
        if segs and (cat.startswith("M") or ch in _JOINERS):
            font = segs[-1][0]
        else:
            font = next((f for f in chain if f.has(ch)), None)
            if font is None:
                if cat.startswith("Z") or cat == "Cc":
                    font = chain[0]
                else:
                    warnings.warn(
                        f"U+{ord(ch):04X} is in none of the fonts {list(chain)}; left out",
                        MissingGlyphWarning,
                        stacklevel=4,
                    )
                    continue
        if segs and segs[-1][0] is font:
            segs[-1] = (font, segs[-1][1] + ch)
        else:
            segs.append((font, ch))
    return segs


def _shape(font: Font, text: str, rtl: bool):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    buf.direction = "rtl" if rtl else "ltr"
    hb.shape(font.hb_font, buf, {})
    return buf.glyph_infos, buf.glyph_positions


def shape_line(text: str, style: Style, base_rtl: bool) -> ShapedLine:
    """Shape one line (no wrapping) into positioned glyphs, left to right."""
    glyphs: list[_Glyph] = []
    pen = 0.0
    for run in visual_runs(text, base_rtl):
        has_rtl_letters = any(_is_rtl_script(c) for c in run.text)
        segs = _font_segments(run.text, style.chain(has_rtl_letters))
        if run.rtl:
            segs = list(reversed(segs))  # logical order inside an RTL run is right to left
        for font, seg in segs:
            scale = style.size / font.upem
            infos, positions = _shape(font, seg, run.rtl)
            for info, pos in zip(infos, positions):
                glyphs.append(
                    _Glyph(font, info.codepoint, pen + pos.x_offset * scale, pos.y_offset * scale)
                )
                pen += pos.x_advance * scale
    return ShapedLine(glyphs, pen, style)


def measure(text: str, style: Style, base_rtl: bool) -> float:
    return shape_line(text, style, base_rtl).width


def _clusters(word: str) -> list[str]:
    """Group combining marks and joiners with their preceding base character."""
    clusters: list[str] = []
    for ch in word:
        if clusters and (unicodedata.category(ch).startswith("M") or ch in _JOINERS):
            clusters[-1] += ch
        else:
            clusters.append(ch)
    return clusters


def _break_word(word: str, style: Style, base_rtl: bool, max_width: float) -> list[str]:
    """Split a single word wider than max_width across lines.

    Refuses Arabic-script words because breaking inside a cursive word alters letter joining.
    """
    if any(unicodedata.bidirectional(ch) == "AL" for ch in word):
        width = measure(word, style, base_rtl)
        raise ValueError(
            f"Arabic word {word!r} is wider than the line ({width:.1f}px > {max_width:.1f}px) "
            "and cannot be broken mid-word without altering letter joining"
        )

    clusters = _clusters(word)
    parts: list[str] = []
    start = 0
    n = len(clusters)
    while start < n:
        lo = start + 1
        hi = n
        best = lo
        while lo <= hi:
            mid = (lo + hi) // 2
            if measure("".join(clusters[start:mid]), style, base_rtl) <= max_width:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        parts.append("".join(clusters[start:best]))
        start = best
    return parts


def wrap(text: str, style: Style, base_rtl: bool, max_width: float) -> list[str]:
    """Greedy word wrap in logical order; oversized non-Arabic words break across lines."""
    words = text.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = w if not cur else f"{cur} {w}"
        if measure(trial, style, base_rtl) <= max_width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
            cur = ""
        if measure(w, style, base_rtl) > max_width:
            parts = _break_word(w, style, base_rtl, max_width)
            lines.extend(parts[:-1])
            cur = parts[-1]
        else:
            cur = w
    lines.append(cur)
    return lines


@lru_cache(maxsize=4096)
def _glyph_bitmap(font: Font, gid: int, size: float):
    font.ft.set_char_size(int(round(size * 64)))
    font.ft.load_glyph(gid, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
    g = font.ft.glyph
    bm = g.bitmap
    if bm.width == 0 or bm.rows == 0:
        return None, 0, 0
    img = Image.frombytes("L", (bm.width, bm.rows), bytes(bm.buffer), "raw", "L", bm.pitch)
    return img, g.bitmap_left, g.bitmap_top


def draw_line(ink: Image.Image, line: ShapedLine, x: float, baseline: float) -> None:
    """Draw a shaped line onto an 'L' ink layer (0 = no ink, 255 = full ink)."""
    for g in line.glyphs:
        img, left, top = _glyph_bitmap(g.font, g.gid, line.style.size)
        if img is None:
            continue
        gx = int(round(x + g.x)) + left
        gy = int(round(baseline - g.y)) - top
        _blit(ink, img, gx, gy)


def _blit(ink: Image.Image, glyph: Image.Image, x: int, y: int) -> None:
    w, h = glyph.size
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, ink.width), min(y + h, ink.height)
    if x0 >= x1 or y0 >= y1:
        return
    part = glyph.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    box = (x0, y0, x1, y1)
    ink.paste(ImageChops.lighter(ink.crop(box), part), box)
