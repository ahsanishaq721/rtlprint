# RtlPrint

Arabic + English receipts for thermal (ESC/POS) printers, in Python.

Most receipt printers have no Arabic font. Send Arabic as text and you get letters that don't join, words in reverse, and prices flipped. RtlPrint draws the whole receipt as a black-and-white image at your printer's width, with joined letters, right-to-left lines and left-to-right numbers, then gives you the bytes the printer understands.

<img src="examples/cafe_ar_en.png" width="420" alt="An Arabic and English cafe receipt drawn by RtlPrint at 80 mm">

That picture is `examples/cafe_ar_en.json`, rendered by the code in this repo (not a photo of a printed receipt yet).

> **Status: early (0.1.0.dev0).** It works and is tested, but the API may change and it is not on PyPI yet. It has not been tested on a real printer yet: the printer bytes are tested, not a printed receipt.

## Quick start

```bash
pip install git+https://github.com/ahsanishaq721/rtlprint
```

```python
from rtlprint import Receipt

r = Receipt(paper="80mm")                       # "58mm" or "80mm"
# r.logo("logo.png")                           # optional: your logo on top
r.title("مقهى النخلة")
r.row("قهوة / Coffee", "30.00")
r.total("الإجمالي / Total", "30.00")
r.qr("https://example.com/orders/1042")         # optional

r.png("receipt.png")       # look at it
data = r.escpos()          # the bytes to send to the printer
print(r.check())           # will the QR still scan after printing? (needs: pip install "rtlprint[check]")
```

That is all you need. Everything below is detail you can read when you need it.

## What it does

- **Correct Arabic:** letters are shaped by HarfBuzz, so they join the way they should. Lines are ordered with a small, receipt-focused part of the Unicode bidi algorithm, so `1,250.50`, `15%` and `VAT No: 300123456700003` stay readable inside Arabic lines.
- **Bilingual lines:** `الإجمالي / Total` on one line, with each script in its own font (Noto Naskh Arabic and Noto Sans, both bundled).
- **New Saudi riyal sign (U+20C1):** the bundled Noto Naskh Arabic v2.021 draws it. Python's own Unicode data doesn't know the character yet; RtlPrint keeps it next to its amount anyway. If your text has U+20C0 (the som sign, an easy mix-up), you get a `LookalikeWarning`.
- **Paper widths:** 58 mm (384 dots), 80 mm (576 dots) or any width in dots.
- **Receipt layout:** title, text (wrapped), rows with 2 or more columns, dividers, totals, logos, QR codes, blank space. In an Arabic receipt the first column is on the right.
- **Logos that print well:** `logo("logo.png")` turns any picture into the black dots a thermal printer prints: transparent backgrounds become white paper (not a black box), the picture is resized to the exact dot width before any dots are made so it stays sharp, flat artwork prints as crisp black and white, and photos are shaded with dots (Atkinson or Floyd-Steinberg). A logo that would print blank is refused with a hint, not printed.
- **QR codes that scan on thermal paper:** `qr("any text")` picks the biggest size that fits your paper in whole dots per square (sharp edges, at most about 3 cm), keeps the white border, and warns you when the data is too much for the paper. `r.check()` then tells you if it will still scan after a thermal print (SAFE / TIGHT / RISKY). Drawn as a bitmap like everything else, so it prints the same on every printer.
- **ZATCA e-invoice QR (Saudi Arabia), as a helper:** `zatca_qr(...)` builds the Base64 TLV text from the ZATCA specification: UTF-8 byte lengths (so Arabic names are right), amounts checked, the 700-character limit enforced. `rtlprint.zatca.decode()` reads any such QR text back, to debug one you scanned. **It is not a certification:** it does not sign anything and does not talk to ZATCA; phase 2 values (hash, signature, key) come from your own signing step.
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

### Logos

```python
r.logo("logo.png")                       # that is all: a sensible size, transparent PNG is fine
r.logo("logo.png", width="60%")          # a share of the printable width, or dots: width=300
```

`logo` takes a file path, a PIL image, bytes, a file object, or `data:image/png;base64,...` text. Options, all optional: `width` (dots like `300`, or `"60%"`; default half the width), `align` (`start`, `center`, `end`), `dither` (`"auto"`, `"none"`, `"floyd"`, `"atkinson"`) and `invert=True` for white-on-black.

What it does for you, in this order: lays a transparent background on white, makes the picture grey and stretches the contrast (a pale logo still prints dark), resizes to the exact number of printer dots, and only then makes the dots. `dither="auto"` looks at the picture: a logo with a few flat colours is printed as plain black and white (crisp edges, solid fills); a picture with smooth shading (a photo) gets dots, using Atkinson (crisp, keeps contrast on small pictures). Choose `"floyd"` for smoother shading.

Tips: line art or flat colours print best. A big solid black area is slow and uses a lot of the print head's power, so a ring beats a filled disc. A white logo on a transparent background prints its shape. SVG is not read: export it as a PNG first. In a JSON template the path is looked up next to the template file, or use `data:` text when there is no file (n8n, AI agents).

### QR codes

```python
r.qr("https://example.com/orders/1042")        # a link, an order number, any text
print(r.check())                                # SAFE, TIGHT or RISKY, and what to do about it
```

**Will my QR scan?** `r.check()` (or `rtlprint check receipt.json`) makes the finished picture a little worse the way a cheap thermal print does (a little blurry, too much ink, too little ink) and reads every QR code back. Each code gets one word: **SAFE** (squares of 4 dots or more: passes everything), **TIGHT** (3 dots: scans when the printer is in good shape, fails when ink is very dark or very light) or **RISKY** (it failed even a slightly imperfect print: use wider paper or less data). It needs a QR reader: `pip install "rtlprint[check]"`. This is a simulation with fixed settings, not a measurement of your printer: a real print stays the final test.

More on QR codes:

```python
r.zatca_qr(                                     # Saudi e-invoice QR (tags 1 to 5)
    seller="مقهى النخلة",
    vat_number="300123456700003",
    timestamp="2026-12-05T10:30:00Z",           # as in your invoice; or an aware datetime
    total="48.50",                              # with VAT
    vat="6.33",
)
```

For phase 2 add `invoice_hash=`, `signature=`, `public_key=` (and `ca_signature=` on simplified invoices) from your signing step: bytes go in as they are, text goes in as UTF-8. The standard says tag 6 is a 32-byte SHA-256 value, while sample QR codes in the ZATCA community show it as Base64 text, so RtlPrint does not guess: pass what ZATCA's validator accepts.

What it checks for you, with a message that says what to fix: a VAT number that is not 15 digits (`strict=False` skips this), a date-time with no time zone, amounts with more than 2 decimals (it never rounds behind your back, so the QR and the invoice show the same number), `1,250.50` with a thousands comma, a value over 255 bytes, a text over 700 characters. Arabic-Indic digits are accepted in numbers.

```python
from rtlprint import zatca

text = zatca.encode("Palm Cafe", "300123456700003", "2026-12-05T10:30:00Z", "48.50", "6.33")
zatca.decode(text)   # {'seller': 'Palm Cafe', 'vat_number': '300123456700003', ...}
```

```bash
rtlprint zatca-qr --seller "Palm Cafe" --vat-number 300123456700003 --time 2026-12-05T10:30:00Z --total 48.50 --vat 6.33
rtlprint zatca-decode "AQlQYWxtIENhZmUC..."
```

Check the result with ZATCA's own tools before you rely on it in production.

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

Line types: `title`, `text` (options `align`: start, center, end; `bold`; `scale`), `row` (`bold`, `scale`, `widths`), `total`, `divider` (dashed, solid, double), `space` (pixels), `logo` (a path or `data:` text; options `width`, `align`, `dither`, `invert`), `qr` (the text; options `align`, `size`, `error`), `zatca_qr` (an object with `seller`, `vat_number`, `timestamp`, `total`, `vat`; same options).

**Mistakes are listed all at once**, each with where it is and what to do, and the command exits with code 2:

```text
rtlprint: 3 problems in the template:
- lines[0] needs exactly one of title, text, row, ...; got 'txt' (did you mean 'text'?)
- lines[1]: scale 0 makes the text 0 dots tall; on this paper use a scale from 0.38 to 10.6 (text from 10 to 276 dots)
- lines[3]: space must be 0 or more, not -4
```

In Python the same list is `TemplateError.errors`. Numbers may be written as text (`"1.5"`) and `true`/`false` may be in quotes, as JSON from forms and n8n often is; anything unclear is refused, never guessed.

**Templates from someone else** (a webhook, a form, an AI agent): use `from_dict(data, allow_files=False)`. A logo must then be `data:image/png;base64,...` text, so the template cannot make RtlPrint open files on your machine. Or pass a folder, `allow_files="logos/"`, to allow only files inside it.

## Use it from your AI assistant (MCP server)

RtlPrint comes with an [MCP](https://modelcontextprotocol.io) server, so Claude, Codex, Cursor, VS Code Copilot, Gemini, Antigravity and any other MCP client can draw receipts and **see the picture** before you print. Ask "make a receipt for my cafe in Arabic and English with a VAT QR code" and the assistant writes the template, looks at the result and fixes it.

The server runs on your computer over stdio, the transport every client supports. The command is the same everywhere:

```bash
uvx --from "rtlprint[mcp]" rtlprint-mcp
```

(Needs [uv](https://docs.astral.sh/uv/). Or `pip install "rtlprint[mcp]"` and use the command `rtlprint-mcp`. Until RtlPrint is on PyPI, write `"rtlprint[mcp] @ git+https://github.com/ahsanishaq721/rtlprint"` in place of `"rtlprint[mcp]"`.)

**Claude Code**

```bash
claude mcp add rtlprint -- uvx --from "rtlprint[mcp]" rtlprint-mcp
```

**Codex**

```bash
codex mcp add rtlprint -- uvx --from "rtlprint[mcp]" rtlprint-mcp
```

or in `~/.codex/config.toml`:

```toml
[mcp_servers.rtlprint]
command = "uvx"
args = ["--from", "rtlprint[mcp]", "rtlprint-mcp"]
```

**Antigravity**

```bash
agy mcp add rtlprint -- uvx --from "rtlprint[mcp]" rtlprint-mcp
```

**Claude Desktop, Cursor, Gemini CLI, Antigravity, Windsurf, VS Code Copilot and most others** use the same JSON block. Put it in the client's MCP file: Claude Desktop `claude_desktop_config.json` (Settings > Developer > Edit Config), Cursor `.cursor/mcp.json`, Gemini CLI `~/.gemini/settings.json`, Antigravity `~/.gemini/config/mcp_config.json`, VS Code Copilot and Claude Code `.mcp.json` in your project:

```json
{
  "mcpServers": {
    "rtlprint": {
      "command": "uvx",
      "args": ["--from", "rtlprint[mcp]", "rtlprint-mcp"]
    }
  }
}
```

What the assistant gets:

| Tool | What it does |
|---|---|
| `receipt_guide` | the template format, rules and a full Arabic + English example |
| `render_receipt` | template in, **picture of the printed receipt** out; every mistake listed with the fix |
| `save_receipt` | saves `name.png` and `name.bin` (ESC/POS bytes for the printer) |
| `check_receipt` | will the QR codes still scan after printing? SAFE / TIGHT / RISKY |
| `decode_zatca_qr` | reads a Saudi e-invoice QR text back into its fields |

Settings (environment variables, both optional): `RTLPRINT_OUTPUT_DIR` is where `save_receipt` writes (default `~/rtlprint-receipts`; existing files are never overwritten). `RTLPRINT_LOGO_DIR` is a folder of logos the assistant may use by file name; without it, a logo must be sent as `data:` text and the server opens no files at all. For example, in the JSON block add `"env": {"RTLPRINT_LOGO_DIR": "C:/shop/logos"}`.

## Agent skill (Claude, Codex, Gemini, Copilot, Antigravity)

[`skills/rtlprint`](skills/rtlprint/SKILL.md) is an [Agent Skill](https://agentskills.io): it teaches your coding assistant how to make good receipts with RtlPrint (collect the facts, never invent a VAT number, render and look, the riyal-sign and money-math pitfalls, ZATCA QR rules) and, for Android apps, the right-to-left rules. It works with or without the MCP server. Copy the folder `skills/rtlprint` into your tool's skills folder:

| Tool | Project folder | Personal folder |
|---|---|---|
| Claude Code | `.claude/skills/rtlprint` | `~/.claude/skills/rtlprint` |
| Codex, Gemini CLI, Antigravity | `.agents/skills/rtlprint` | Gemini `~/.gemini/skills/rtlprint`, Antigravity `~/.gemini/config/skills/rtlprint` |
| VS Code Copilot | `.github/skills/rtlprint` | `~/.copilot/skills/rtlprint` |

Gemini CLI can also install it straight from GitHub:

```bash
gemini skills install https://github.com/ahsanishaq721/rtlprint.git --path skills/rtlprint
```

The template format inside the skill (`references/template.md`) is the same text as `rtlprint guide` and the MCP tool `receipt_guide`.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The tests cover the bidi runs, shaping and font fallback, layout, the ESC/POS bytes, the JSON checks and the CLI. Junk values (None, true, NaN, -1, huge numbers, lists) are put into every option of every line type: only a clear error or a valid receipt may come out, never a crash. QR codes are tested by drawing them and scanning the picture (and the printer bytes) back with a QR reader, so a code that looks right but does not scan fails the tests. They also compare the example receipt with a saved golden image, so a change that moves pixels shows up. Run `pytest --update-golden` after a change you meant to make.

## Not done yet

- Line breaking inside very long words; explicit bidi controls (LRI, RLI and friends)
- A tested print on real printers (so far only the bytes are tested)
- A Kotlin version for Android apps, checked against the same golden images

## Related

- [khatt](https://github.com/DrEssam97/khatt): correct Arabic text for Python in general (images, subtitles, terminal art), with a simple `receipt_image`. If you only need Arabic text on an image, look at it.
- [python-escpos](https://github.com/python-escpos/python-escpos): talks to the printer.

## License

Code: MIT. Fonts in `src/rtlprint/fonts/`: Noto, SIL Open Font License 1.1 (licence files next to them).
