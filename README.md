# RtlPrint

Arabic + English receipts for thermal (ESC/POS) printers, in Python.

Most receipt printers have no Arabic font. Send Arabic as text and you get letters that don't join, words in reverse, and prices flipped. RtlPrint draws the whole receipt as a black-and-white image at your printer's width, with joined letters, right-to-left lines and left-to-right numbers, then gives you the bytes the printer understands.

<img src="examples/cafe_ar_en.png" width="420" alt="An Arabic and English cafe receipt drawn by RtlPrint at 80 mm">

That picture is `examples/cafe_ar_en.json`, rendered by the code in this repo (not a photo of a printed receipt yet).

> **Status: early (0.1.0.dev0).** It works and is tested, but the API may change and it is not on PyPI yet.

## What it does

- **Correct Arabic:** letters are shaped by HarfBuzz, so they join the way they should. Lines are ordered with a small, receipt-focused part of the Unicode bidi algorithm, so `1,250.50`, `15%` and `VAT No: 300123456700003` stay readable inside Arabic lines.
- **Bilingual lines:** `الإجمالي / Total` on one line, with each script in its own font (Noto Naskh Arabic and Noto Sans, both bundled).
- **New Saudi riyal sign (U+20C1):** the bundled Noto Naskh Arabic v2.021 draws it. Python's own Unicode data doesn't know the character yet; RtlPrint keeps it next to its amount anyway.
- **Paper widths:** 58 mm (384 dots), 80 mm (576 dots) or any width in dots.
- **Receipt layout:** title, text (wrapped), rows with 2 or more columns, dividers, totals, blank space. In an Arabic receipt the first column is on the right.
- **Output:** a 1-bit image, a PNG, and ESC/POS raster bytes (`GS v 0`, sent in bands, then feed and cut).
- **Also Urdu and Persian:** same engine, same font (it has ٹ ڈ ڑ ں ھ ے and Persian digits).
- **No system libraries:** HarfBuzz and FreeType come inside their Python wheels.

## Install

```bash
pip install git+https://github.com/ahsanishaq721/rtlprint
```

## Use it from Python

```python
from rtlprint import Receipt

r = (
    Receipt(paper="80mm", direction="rtl")
    .title("مقهى النخلة")
    .text("Palm Cafe", align="center", bold=True)
    .divider()
    .row("قهوة عربية / Arabic coffee", "2", "30.00", widths=[3, 1, 1.4])
    .divider("double")
    .total("الإجمالي / Total", "30.00 ⃁")
)

r.png("receipt.png")       # look at it
data = r.escpos()          # print it
```

Send `data` with anything that talks to your printer, for example [python-escpos](https://github.com/python-escpos/python-escpos) (`printer._raw(data)`), or straight to a network printer:

```python
import socket
PRINTER_IP = "..."  # your printer's address on the local network
with socket.create_connection((PRINTER_IP, 9100)) as s:
    s.sendall(data)
```

## Use it from JSON (other languages, n8n, AI agents)

```json
{
  "paper": "58mm",
  "direction": "rtl",
  "lines": [
    {"title": "مقهى النخلة"},
    {"row": ["قهوة عربية / Arabic coffee", "30.00"]},
    {"divider": "dashed"},
    {"total": ["الإجمالي / Total", "30.00"]}
  ]
}
```

```bash
rtlprint render receipt.json -o receipt.png --escpos receipt.bin
```

Line types: `title`, `text` (options `align`: start, center, end; `bold`; `scale`), `row` (`bold`, `scale`, `widths`), `total`, `divider` (dashed, solid, double), `space` (pixels). A bad template stops with a message that names the line, and the command exits with code 2.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The tests cover the bidi runs, shaping and font fallback, layout, the ESC/POS bytes, the JSON checks and the CLI. They also compare the example receipt with a saved golden image, so a change that moves pixels shows up. Run `pytest --update-golden` after a change you meant to make.

## Not done yet

- QR codes (including the ZATCA simplified-invoice QR), logos with dithering
- Line breaking inside very long words; explicit bidi controls (LRI, RLI and friends)
- A tested print on real printers (so far only the bytes are tested)
- An MCP server and agent skill: "make a receipt from this description or photo"
- A Kotlin version for Android apps, checked against the same golden images

## Related

- [khatt](https://github.com/DrEssam97/khatt): correct Arabic text for Python in general (images, subtitles, terminal art), with a simple `receipt_image`. If you only need Arabic text on an image, look at it.
- [python-escpos](https://github.com/python-escpos/python-escpos): talks to the printer.

## License

Code: MIT. Fonts in `src/rtlprint/fonts/`: Noto, SIL Open Font License 1.1 (licence files next to them).
