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

## QR codes

- **Bitmap, not the printer's own QR command.** `GS ( k` works differently per printer, cannot be previewed and cannot be tested. A drawn QR is the same everywhere and a test can scan it.
- **`segno` makes the matrix** (pure Python, no dependencies). `qr.py` chooses the size: whole dots per square (no blur), at most 6 dots a square, at least 1 square of white each side plus the paper margin, and a 4-square white band above and below. Level M by default; it drops to L only when that makes the squares bigger and they would otherwise be under 4 dots (bigger squares scan better than more repair data). Below 3 dots it warns (`QRTooSmallWarning`); it fails when the code cannot fit at all. Errors come at the `.qr()` call, not later at render time.
- **Scan-check (`check.py`).** `Receipt.check()` takes the finished picture and makes it worse in three ways (blur plus a high or low black/white cut-off, which stand for too much and too little ink; a mild pair and a harsh pair), then asks zxing-cpp to read every QR code. SAFE = survives all of it, TIGHT = survives the mild damage only, RISKY = fails a mild one. On our test data this separates the sizes cleanly: 2 dots fails, 3 dots is TIGHT, 4 dots and up is SAFE (checked with 25, 41 and 69 squares). The settings are our choice of plausible damage, **not measured on a printer**; the check says so in its output. zxing-cpp is an optional extra (`rtlprint[check]`) so the library itself stays small. Equal codes on one receipt are matched one to one, so a missing second copy is not hidden by the first. A soft-focus test was dropped because it never changed a verdict.
- **ZATCA text (`zatca.py`)** follows the "Electronic Invoice Security Features Implementation Standards" v1.2, section 4.1: tag and length one byte each, length in UTF-8 **bytes**, Base64, at most 700 characters, ISO 8601 time stamp. Three choices of ours: amounts are never rounded silently (more than 2 decimals is an error), a naive date-time is refused (the QR could be hours off), and tags 6 to 9 are passed through as given, because the standard (32 raw bytes for tag 6) and community samples (Base64 text) disagree and signing is not this library's job.
- **Test vector:** the "Bobs Basement Records" sample from the ZATCA community page (field values and lengths of tags 1 to 5), written out by hand in `tests/test_zatca.py`.

## Tests

`pytest` covers the bidi runs, shaping and font fallback, layout, ESC/POS bytes, template errors and the CLI. `tests/golden/cafe_ar_en_80mm.png` is the saved example receipt; the test allows 0.2% of pixels to differ (FreeType and HarfBuzz builds differ slightly). Breaking bidi on purpose changed about 13,800 pixels against a limit of about 800, so the golden test does catch real mistakes. Regenerate with `pytest --update-golden` only after a change you meant.

## Not verified

A print on a real printer (so also whether the scan-check's SAFE/TIGHT/RISKY matches paper: its damage settings are our guess, and it was only read back by zxing-cpp, not by phone cameras); the ZATCA validator on a QR we made (the SDK was not run; the format follows the standard's text and one community sample); tags 6 to 9 byte formats; whether the VAT-number rule "15 digits" holds for every taxpayer (the standard text read does not state it); Arabic readers' opinion of the layout (the author checked the picture, not a native reader); very long words without spaces; fonts other than the two bundled.
