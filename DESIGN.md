# How RtlPrint is built, and why

Short notes for contributors (and for the next person who opens the code).

## Pipeline

`Receipt` (receipt.py) keeps a list of lines. `image()` builds each line when called:
text is wrapped (`text.wrap`), each line is split into direction runs (`bidi.visual_runs`),
each run is split by font (`text._font_segments`), shaped by HarfBuzz (`text._shape`), and
the glyphs are drawn by FreeType onto one grayscale "ink" layer. A threshold turns the ink
into a 1-bit image. `escpos.job` turns that image into `GS v 0` raster bands.

## Choices and the reason

- **Bitmap, not text.** Most receipt printers have no Arabic font or shaping. An image prints the same on every printer.
- **HarfBuzz + FreeType, not Pillow's own text.** Pillow only shapes Arabic when its `raqm` feature is present, and the standard Windows wheel has none (checked: `features.check("raqm")` is False). `uharfbuzz` and `freetype-py` ship their libraries in the wheel, so the output is the same on Windows, Linux and macOS.
- **A small bidi of our own (`bidi.py`).** Needed for receipts: Arabic words, Latin words, numbers, `15%`, currency signs. Not implemented: explicit controls (LRI, RLI, embeddings) and several paragraphs. Number rules follow UAX #9 (W4 to W7, N1, N2, I1, I2, L2). If you need the full algorithm, swap in `python-bidi` behind `visual_runs`.
- **Unknown code points count as currency signs.** Python's Unicode data does not know U+20C1 (Saudi riyal sign, Unicode 17), so it has no bidi class; treating it like a currency sign keeps it next to its amount.
- **Two fonts with per-character fallback.** Noto Naskh Arabic (Arabic, Urdu, Persian letters, digits, U+20C1) and Noto Sans (Latin). Naskh has no `/` or Latin letters, so those fall to Noto Sans. A character in no font is left out and raises `MissingGlyphWarning`; it is never drawn as a box.
- **Layout is the receipt's direction.** `direction="rtl"` puts the start of every line and the first column on the right. Columns: first cell wraps at its start, last cell sits at the end, middle cells are centred in their share.
- **No dithering yet.** Text is thresholded. Logos need dithering and will get it with the logo feature.

## Tests

`pytest` covers the bidi runs, shaping and font fallback, layout, ESC/POS bytes, template errors and the CLI. `tests/golden/cafe_ar_en_80mm.png` is the saved example receipt; the test allows 0.2% of pixels to differ (FreeType and HarfBuzz builds differ slightly). Breaking bidi on purpose changed about 13,800 pixels against a limit of about 800, so the golden test does catch real mistakes. Regenerate with `pytest --update-golden` only after a change you meant.

## Not verified

A print on a real printer; Arabic readers' opinion of the layout (the author checked the picture, not a native reader); very long words without spaces; fonts other than the two bundled.
