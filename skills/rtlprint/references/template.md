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
- **Quantity and price:** do not write `2 x 6.50` in one cell of an `rtl` receipt. The Latin `x`
  starts a left-to-right run and the cell prints as `x 6.50 2`. Use one cell for each: quantity,
  price, amount.
- **Saudi simplified tax invoice (B2C):** ZATCA requires the visible fields in Arabic (English may be
  added) and a QR code: use `zatca_qr`. `vat_number` is 15 digits; `timestamp` is the invoice's
  issue date and time as on the invoice, with no zone: `"2026-12-09T14:20:00"` for 14:20. That is
  what ZATCA's own SDK (3.4.9) writes, and ZATCA's test sandbox accepts it. The same time in UTC
  (`"2026-12-09T11:20:00Z"`) is accepted too. Never the local time with a `Z`
  (`"2026-12-09T14:20:00Z"`): the sandbox warns that the time does not match.
  `total` includes VAT; amounts have at most 2 decimals.
  RtlPrint builds the QR text the way ZATCA's specification describes. It is a helper, not a
  certification, and it signs nothing.
  `zatca_qr` in a template makes tags 1 to 5: seller, VAT number, time, total, VAT. A phase 2
  (integration phase) simplified invoice must carry tags 1 to 9, and tags 6 to 9 (invoice hash,
  signature, public key, ZATCA's stamp signature) come from the signing step of the user's own
  e-invoicing system; RtlPrint cannot make them. When that system gives the finished QR text, draw
  it as it is with `{"qr": "<that text>"}`.
- **Saudi standard tax invoice (B2B, a business buyer):** ZATCA must clear it before the buyer gets
  it, and ZATCA makes its QR text during clearance (tags 1 to 8, no tag 9). Never build that QR
  yourself with `zatca_qr`: draw the text ZATCA returned, unchanged, with `{"qr": "<that text>"}`.
  The legal invoice is an XML or PDF/A-3 file; a thermal print is only a visual copy of it. The
  visible fields must be in Arabic here too. RtlPrint does not sign or clear anything.
- **Copying a receipt from a photo:** read it field by field and write down only what you can read;
  an unreadable value stays empty and goes on a list for the user, never a guess. Then check the
  numbers with `check_totals` (or `rtlprint totals reading.json`): one wrong digit breaks a
  quantity x price, a sum or the VAT split, and the answer names the line. Ask the user for every
  value that is still missing, and check an answer about something partly readable against the part
  you could read. The photo gives the layout and the items: the new receipt's date, time and
  number belong to the new sale, so never copy the old ones into a QR code.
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

## Checking numbers read from a photo: `check_totals`

Give it what you read, as one object (MCP tool `check_totals`, or a file for `rtlprint totals`):

```text
{"items": [{"name": "Milk", "qty": "2", "price": "6.50", "amount": "13.00"},
           {"name": "Rice", "qty": "1", "price": "41.00", "amount": null}],
 "subtotal": "46.96", "vat": "7.04", "total": "54.00", "vat_rate": "15", "paid": "100.00", "change": "46.00"}
```

`null` = printed but unreadable. A key left out = the receipt does not print it. `qty` left out
means 1. `prices_include_vat` is true unless the line prices are before VAT; one VAT rate only. Numbers
are text or numbers, with a dot for decimals and no currency or unit. The answer lists each check
as OK, NOTE (a cent of till rounding), MISMATCH (a digit is probably misread: look at the photo
again) or MISSING (not read: ask the user). A number it works out for a missing value is a
candidate to confirm with the user, not a reading.

Real receipts differ, so the check has a few more keys:

- **Whole-amount currencies** (rupiah, yen, won): add `"decimals": 0`. Write the digits only:
  `43636`, not `43.636` (a dot there is a thousands mark).
- **No VAT printed at all:** `"vat_rate": "0"`.
- **`service`, `discount`, `rounding`:** extra lines between the subtotal and the total. A discount
  is a positive number; rounding keeps its sign (`"-0.01"`). Set `"vat_on_service": false` when VAT
  is not charged on the service line. A discount printed as its own line with a minus can also be an
  item with a negative `amount`.
- **Paid** is a positive number even when the receipt prints it with a minus.
- When the unit price is before VAT and the line amount is after it, the answer says so (NOTE).
- If a MISMATCH stays after a careful second look, the receipt may follow a rule of its own (VAT
  worked out before a discount, for example). Tell the user; do not change numbers to fit.

## Errors

A bad template is refused with every problem listed at once, each starting with where it is
(`lines[3].scale: ...`) and saying what to use instead. Fix all of them and try again.
