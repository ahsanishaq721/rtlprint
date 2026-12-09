---
name: rtlprint
description: Makes receipts for thermal (ESC/POS) printers in Arabic + English (also Urdu, Persian or English only) with the RtlPrint library - correct joined letters, right-to-left lines, the Saudi riyal sign, logos, QR codes and Saudi ZATCA e-invoice QR codes - and checks the printed picture before anything is printed. Use when the user wants a receipt, bill, invoice slip or POS printout designed, generated, fixed or copied from a photo of a paper receipt, or asks about Arabic text on a receipt printer, ESC/POS bytes, 58mm/80mm paper, or a ZATCA QR code.
license: MIT
compatibility: Needs Python 3.10+ with the rtlprint package (pip install rtlprint), or the rtlprint MCP server (tools named render_receipt, save_receipt).
---

# Receipts with RtlPrint

RtlPrint draws a whole receipt as a black-and-white picture at the printer's width and turns it
into ESC/POS bytes. Arabic works on every printer this way, because most receipt printers have no
Arabic font and sending Arabic as text prints broken, reversed letters.

## Which way to run it

1. **MCP tools available** (`render_receipt`, `save_receipt`, `check_receipt`, `receipt_guide`):
   use them. `render_receipt` returns the picture; look at it.
2. **Otherwise, the command line** (after `pip install rtlprint`):
   `rtlprint render receipt.json -o receipt.png --escpos receipt.bin`, then open `receipt.png`.
3. **Inside the user's Python code:** the `Receipt` builder (example below).

The template format (every line type, option and limit, with a full example) is in
[references/template.md](references/template.md). Read it before writing the first template.
(The same text comes from `rtlprint guide` and the MCP tool `receipt_guide`.)

## Workflow

Copy this checklist and tick it off:

```
- [ ] 1. Collect the facts from the user (never invent them)
- [ ] 2. Write the JSON template
- [ ] 3. Render it and LOOK at the picture
- [ ] 4. Fix every listed error or visual problem, render again
- [ ] 5. If there is a QR code: run the scan-check
- [ ] 6. Save PNG + printer bytes; tell the user how to send the bytes
```

**1. Facts.** Shop name (in both languages if both are used), items with quantity and price, VAT
rate and VAT number, date and time, paper width (58mm or 80mm; ask if unknown, default 80mm).
From a photo of a paper receipt: copy what is printed, field by field, and list anything that is
unreadable instead of guessing it. Never make up a VAT number, price, address or date; ask, or
leave the line out.

**2. Template.** Start from the example in the reference. Keep the user's words for item names.

**3. Render and look.** Check in the picture: letters joined (Arabic is not shown as separate
letters), right-to-left order, columns lined up, numbers readable, nothing cut at the edges,
totals where the user expects them.

**4. Errors.** A bad template comes back with every problem at once, each starting with where it
is (`lines[3].scale: ...`) and what to use instead. Fix them all, then render again.

**5. QR check.** `check_receipt` (MCP), `rtlprint check receipt.json`, or `receipt.check()` says
SAFE, TIGHT or RISKY for each QR code. RISKY: shorten the QR text or use 80mm paper.

**6. Save and print.** `save_receipt` (MCP) or `--escpos receipt.bin` writes the printer bytes.
Printing itself is the user's step: they send the bytes over USB, Bluetooth or network port 9100,
for example with python-escpos (`printer._raw(data)`). Do not send anything to a printer yourself
unless the user asks.

## Gotchas (each one has broken real receipts)

- **Riyal sign:** the Saudi riyal sign is U+20C1, written `\u20c1` in JSON, after the amount:
  `"48.50 \u20c1"`. Apps that adopted the sign before Unicode 17 (Sep 2025) often store U+20C0
  (the Kyrgyz som sign) or U+FDFC (the Iranian rial sign) and draw it with a custom font; copied
  into a receipt, that prints the wrong sign. RtlPrint warns about U+20C0. When unsure, write `SAR`.
- **Money math:** compute with Python `Decimal`, never in your head, and keep it consistent:
  subtotal + VAT = total. When prices include 15% VAT: subtotal = total / 1.15, rounded to 2 places,
  and VAT = total - subtotal. Prefer the numbers from the user's own system when they have them.
- **Numbers stay plain:** `"1250.50"`, no thousands comma in ZATCA fields, no words. RtlPrint keeps
  digits left-to-right inside Arabic lines by itself; do not add bidi control characters.
- **Bilingual labels:** `"الإجمالي / Total"` on one line works and is the common Gulf style.
- **Columns:** use the same `widths` on the header row and every item row.
- **`align: "start"`** is the RIGHT side in an `rtl` receipt. Use `start`/`center`/`end`, not left/right.
- **Logo width `"50"` is refused** (50 dots or 50%?). Write `200` or `"50%"`.
- **Logos over MCP** must be `data:image/png;base64,...` text unless the server was given a logo
  folder (`RTLPRINT_LOGO_DIR`); then the file name inside that folder works.
- **Saudi simplified tax invoice (B2C):** visible fields must be in Arabic (English may be added),
  and it needs the ZATCA QR: `zatca_qr` with `seller`, `vat_number` (15 digits), `timestamp`
  (the invoice's date and time as on the invoice, no zone: `2026-12-09T14:20:00`, as ZATCA's SDK
  writes it; never the local time with a `Z`, ZATCA's sandbox warns on that), `total`
  (with VAT), `vat`, at most 2 decimals. RtlPrint builds the QR text from ZATCA's specification; it is a helper, not a
  certification, and it signs nothing. Say so if the user asks about compliance.
- **Not every receipt is Arabic:** for an English-only receipt use `"direction": "ltr"`.

## Python example

```python
from rtlprint import Receipt

r = Receipt(paper="80mm", direction="rtl")
r.title("مخبز الريان")
r.text("Al Rayyan Bakery", align="center", bold=True)
r.divider()
r.row("خبز تميس / Tamees bread", "2", "4.00", widths=[3, 1, 1.4])
r.row("كرواسون / Croissant", "1", "6.50", widths=[3, 1, 1.4])
r.divider("double")
r.total("الإجمالي / Total", "10.50 \u20c1")
r.png("receipt.png")   # look at it
data = r.escpos()      # bytes for the printer
```

## Android apps (only when the user's own app is Android)

If the receipt or prices are also shown inside an Android app (a POS screen, a receipt preview),
read [references/android-rtl.md](references/android-rtl.md): rules for Arabic layouts, numbers
inside Arabic text, locales and the riyal sign on Android.
