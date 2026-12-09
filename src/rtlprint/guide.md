# RtlPrint receipt template guide

A receipt is one JSON object. RtlPrint draws it as a black-and-white picture for a thermal
(ESC/POS) printer: Arabic letters joined, right-to-left lines, numbers left-to-right.

## Smallest receipt

```json
{"paper": "80mm", "direction": "rtl", "lines": [
  {"title": "مقهى النخلة"},
  {"row": ["قهوة / Coffee", "30.00"]},
  {"total": ["الإجمالي / Total", "30.00 \u20c1"]}
]}
```

## Top level (all optional except lines)

| key | values | default |
|---|---|---|
| `paper` | `"58mm"` (384 dots), `"80mm"` (576 dots) or a width in dots 96-2048 | `"80mm"` |
| `direction` | `"rtl"` (Arabic, Urdu, Persian: start = right side) or `"ltr"` | `"rtl"` |
| `font_size` | text height in dots, 10 to half the printable width | 22 (58mm), 26 (80mm) |
| `margin` | dots on each side | 2% of the width |
| `line_spacing` | 0.8 to 3 | 1.1 |
| `threshold` | 1-255, ink level that becomes black | 100 |
| `lines` | list of line objects, top to bottom | required |

## Lines: each object has exactly ONE of these keys

| line | value | options |
|---|---|---|
| `title` | text, centred and bold | `scale` (default 1.4) |
| `text` | text, wrapped to the paper | `align` (`start`, `center`, `end`), `bold`, `scale` |
| `row` | list of 2+ cells: `["item", "qty", "price"]` | `bold`, `scale`, `widths` (one number per cell, like `[3, 1, 1.4]`) |
| `total` | `[label, amount]`, bold and slightly bigger | none |
| `divider` | `"dashed"`, `"solid"` or `"double"` | none |
| `space` | blank gap in dots, or `true` for the default gap | none |
| `logo` | `"data:image/png;base64,..."` (or a file path where files are allowed) | `width` (dots like `200`, or `"60%"`), `align`, `dither` (`auto`, `none`, `floyd`, `atkinson`), `invert` |
| `qr` | the text or link to encode | `align`, `size` (dots), `error` (`L`, `M`, `Q`, `H`) |
| `zatca_qr` | object: `seller`, `vat_number`, `timestamp`, `total`, `vat` | `align`, `size`, `error` |

Layout rules: in a `row` the first cell is at the start side (right in `rtl`) and wraps; the last
cell sits at the end side; middle cells are centred. `align: "start"` is the right side in an `rtl`
receipt and the left side in an `ltr` one. `scale` multiplies the text size (text must stay
between 10 dots and half the paper width).

## Writing good receipts

- **Arabic + English on one line:** `"قهوة عربية / Arabic coffee"`. Each script gets its own font.
- **Saudi riyal sign:** U+20C1 (`\u20c1`), after the amount: `"48.50 \u20c1"`. NOT U+20C0 (that is the
  Kyrgyz som sign; RtlPrint warns about it). For data and other currencies write `SAR`, `AED`, `PKR`.
- **Numbers:** keep them as plain digits with a dot: `"1250.50"`. Do not translate prices into words.
- **Date and time in an `rtl` receipt:** a line of only numbers is laid out right to left, so
  `"2026-12-08 09:15"` prints as `09:15 2026-12-08`. Put a label in front:
  `"التاريخ / Date: 2026-12-08 09:15"` keeps date then time.
- **Item tables:** use the same `widths` on the header row and every item row so columns line up.
- **Saudi simplified tax invoice (B2C):** ZATCA requires the visible fields in Arabic (English may be
  added) and a QR code: use `zatca_qr`. `vat_number` is 15 digits; `timestamp` is the invoice's
  issue date and time as on the invoice, with no zone: `"2026-12-09T14:20:00"` for 14:20. That is
  what ZATCA's own SDK (3.4.9) writes, and ZATCA's test sandbox accepts it. The same time in UTC
  (`"2026-12-09T11:20:00Z"`) is accepted too. Never the local time with a `Z`
  (`"2026-12-09T14:20:00Z"`): the sandbox warns that the time does not match.
  `total` includes VAT; amounts have at most 2 decimals.
  RtlPrint builds the QR text the way ZATCA's specification describes. It is a helper, not a
  certification, and it signs nothing.
- **Logos:** flat artwork (one or two colours) prints best. Photos are shaded with dots.
- **QR codes:** the size is picked for you. Long text makes small squares; prefer a short link.
- **Do not invent facts:** shop names, VAT numbers, prices and dates come from the user. When one is
  missing, ask or leave it out; never make up a VAT number.

## Example: cafe receipt, Arabic + English, 80 mm

```json
{
  "paper": "80mm",
  "direction": "rtl",
  "lines": [
    {"title": "مقهى النخلة"},
    {"text": "Palm Cafe", "align": "center", "bold": true},
    {"text": "الرقم الضريبي / VAT No: 300123456700003", "align": "center", "scale": 0.85},
    {"divider": "dashed"},
    {"row": ["الصنف / Item", "الكمية", "السعر"], "bold": true, "widths": [3, 1, 1.4]},
    {"row": ["قهوة عربية / Arabic coffee", "2", "30.00"], "widths": [3, 1, 1.4]},
    {"row": ["كعكة التمر / Date cake", "1", "12.50"], "widths": [3, 1, 1.4]},
    {"divider": "dashed"},
    {"row": ["المجموع قبل الضريبة / Subtotal", "36.96 \u20c1"]},
    {"row": ["ضريبة القيمة المضافة 15% / VAT", "5.54 \u20c1"]},
    {"divider": "double"},
    {"total": ["الإجمالي / Total", "42.50 \u20c1"]},
    {"zatca_qr": {"seller": "مقهى النخلة", "vat_number": "300123456700003",
                  "timestamp": "2026-12-05T10:30:00Z", "total": "42.50", "vat": "5.54"}},
    {"text": "شكراً لزيارتكم / Thank you", "align": "center"}
  ]
}
```

## Errors

A bad template is refused with every problem listed at once, each starting with where it is
(`lines[3].scale: ...`) and saying what to use instead. Fix all of them and try again.
