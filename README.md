# RtlPrint

<!-- mcp-name: io.github.ahsanishaq721/rtlprint -->

**Arabic and English receipts for thermal printers, with the Arabic drawn correctly. A free Python library that also works with your AI assistant.**

[![tests](https://github.com/ahsanishaq721/rtlprint/actions/workflows/ci.yml/badge.svg)](https://github.com/ahsanishaq721/rtlprint/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![Left: Arabic drawn letter by letter, so the letters don't join and the words run backwards. Right: the same lines drawn by RtlPrint, joined and in the right order.](docs/images/before-after.png)

**The problem:** send Arabic to a receipt printer as plain text and it often comes out backwards, with every letter cut apart ([a real example](https://github.com/python-escpos/python-escpos/issues/633)).

**The fix:** RtlPrint draws the whole receipt as a picture, at your printer's exact width, and gives you the bytes to print it.

## What you get

| What RtlPrint does | Why it helps you |
|---|---|
| Joins Arabic letters, sets each line right to left, keeps prices and VAT numbers the right way round | Your customers can read the receipt, and your printer needs no Arabic font |
| Makes a picture of the receipt first, for 58 mm, 80 mm or any other width | You see mistakes on the screen, before you use any paper |
| Adds your logo and QR codes, and tests if the QR codes should still scan after a poor print | You find a QR code that is too small before your customers do |
| Builds the Saudi e-invoice (ZATCA) QR code for simplified invoices | You don't have to write ZATCA's QR format yourself |
| Takes Python code or a JSON file | You can use it from any language, or from n8n |
| Comes with an MCP server, the standard way to add a tool to Claude, Codex, Cursor, Copilot or Gemini | You ask for a receipt in plain words and get it back as a picture and a print file |
| Helps your AI assistant copy an old paper receipt from a photo ([see how](#try-it-a-receipt-from-a-photo)) | Numbers that don't add up are pointed out, and what can't be read is asked, not guessed |

**Good for:** anyone who builds POS, restaurant or shop software for Arabic-speaking customers. Urdu and Persian work too.

**What it is not:** a POS or billing app. It makes the receipt, and your software sends it to the printer. It doesn't sign invoices or send them to ZATCA.

> [!NOTE]
> RtlPrint is new (version 0.1). Its tests pass on Windows and Linux, but nobody has printed with it on a real printer yet. If you have a thermal printer, [tell us how it went](https://github.com/ahsanishaq721/rtlprint/issues/new?template=2-printer-report.yml).

## What the receipts look like

| Cafe, 80 mm | Bakery, 58 mm | Tea shop, 58 mm |
|:---:|:---:|:---:|
| <img src="docs/images/receipt-cafe-80mm.png" width="260" alt="Arabic and English cafe receipt with a logo, item table, VAT lines and a Saudi e-invoice QR code"> | <img src="docs/images/receipt-bakery-58mm.png" width="200" alt="Saudi simplified tax invoice in Arabic and English with a ZATCA QR code"> | <img src="docs/images/receipt-urdu-58mm.png" width="200" alt="Urdu and English tea shop receipt with a QR code"> |
| Arabic + English, logo, ZATCA QR | Saudi simplified tax invoice | Urdu + English |

All three were drawn by RtlPrint ([`docs/make_images.py`](docs/make_images.py)). The shops, VAT numbers and prices are made up.

## Quick start

You need Python 3.10 or newer.

**1. Install**

```bash
pip install rtlprint
```

**2. Make a receipt and look at it**

```python
from rtlprint import Receipt

r = Receipt(paper="80mm")              # or "58mm"
r.title("مقهى النخلة")
r.row("قهوة / Coffee", "30.00")
r.total("الإجمالي / Total", "30.00")

r.png("receipt.png")                    # open this picture
data = r.escpos()                       # the same receipt, as bytes for the printer
```

**3. Print it**

Network receipt printers usually take print data on port 9100:

```python
import socket

PRINTER_IP = "..."  # your printer's IP address on your network
with socket.create_connection((PRINTER_IP, 9100)) as s:
    s.sendall(data)
```

For USB and Bluetooth printers, use [python-escpos](https://github.com/python-escpos/python-escpos): `printer._raw(data)`.

Try [the python-escpos example](examples/print_escpos.py) from the repository root. By default it sends the receipt to an in-memory `Dummy` printer.

```bash
python -m pip install python-escpos
python examples/print_escpos.py
```

To print on a network printer, run `python examples/print_escpos.py --host 192.0.2.10` with your printer's address in place of `192.0.2.10`. The example uses TCP port 9100.

**Don't want to write code?** [Add RtlPrint to your AI assistant](#ai-assistants-mcp-server) and ask for a receipt in plain words, or [give it a photo of an old one](#try-it-a-receipt-from-a-photo).

## Pick how you use it

| You are | Use | Jump to |
|---|---|---|
| Writing Python | `Receipt(...)`, one line of code per receipt line | [Python](#python) |
| Using another language, or n8n | a JSON template and the `rtlprint` command | [JSON and the command line](#json-and-the-command-line) |
| Asking Claude, Codex, Cursor, Copilot or Gemini | the MCP server: your assistant makes the receipt and gets a picture of it back | [AI assistants](#ai-assistants-mcp-server) |
| Letting an AI write your code | the agent skill: it teaches your assistant the rules | [Agent skill](#agent-skill) |
| Copying a paper receipt from a photo | the MCP server, with `check_totals` to catch a misread number | [A receipt from a photo](#try-it-a-receipt-from-a-photo) |

## How it works

![You give RtlPrint Python code, a JSON template, or a request to your AI assistant. RtlPrint joins the Arabic letters, puts each line in reading order, lays it out at your paper width and draws black and white dots. You get a PNG to look at and ESC/POS bytes for your receipt printer.](docs/images/how-it-works.png)

Because the printer gets a picture, it doesn't need an Arabic font or an Arabic code page. The PNG shows exactly the dots that are sent to the printer.

## Python

```python
from rtlprint import Receipt

RIYAL = "\u20c1"  # the new Saudi riyal sign

r = (
    Receipt(paper="80mm", direction="rtl")
    .title("مقهى النخلة")
    .text("Palm Cafe", align="center", bold=True)
    .divider()
    .row("قهوة عربية / Arabic coffee", "2", "30.00", widths=[3, 1, 1.4])
    .divider("double")
    .total("الإجمالي / Total", f"30.00 {RIYAL}")
)
r.png("receipt.png")
```

Line types: `title`, `text` (wrapped), `row` (2 or more columns), `total`, `divider` (dashed, solid, double), `space`, `logo`, `qr` and `zatca_qr`. In an Arabic receipt (`direction="rtl"`, the default) the first column is on the right. For an English-only receipt use `direction="ltr"`.

Paper: `"58mm"` (384 dots), `"80mm"` (576 dots), or any width in dots.

<details>
<summary><b>Logos</b></summary>

```python
r.logo("logo.png")                 # a sensible size; a transparent PNG is fine
r.logo("logo.png", width="60%")    # a share of the paper width, or dots: width=300
```

`logo` takes a file path, a PIL image, bytes, a file object, or `data:image/png;base64,...` text. Options: `width`, `align` (`start`, `center`, `end`), `dither` (`"auto"`, `"none"`, `"floyd"`, `"atkinson"`) and `invert=True` for white on black.

RtlPrint puts a transparent background on white paper (not a black box), stretches the contrast so a pale logo still prints dark, and resizes to the exact number of printer dots before it makes the dots, so the logo stays sharp. Flat artwork prints as crisp black and white; photos get shaded with dots. A logo that would print blank is refused with a hint.

Tips: line art prints best. A big solid black area is slow and hard on the print head, so a ring beats a filled circle. SVG isn't read: export a PNG first.

</details>

<details>
<summary><b>QR codes, and "will it scan?"</b></summary>

```python
r.qr("https://example.com/orders/1042")   # a link, an order number, any text
```

RtlPrint picks the biggest QR size that fits your paper in whole dots, keeps the white border, and warns you when there's too much data for the paper.

`r.check()` tells you if the QR codes will still scan after a cheap thermal print. It makes the picture a bit blurry, then too dark, then too light, and reads every code back. Each code gets one word:

- **SAFE**: passes every test.
- **TIGHT**: scans when the printer is in good shape, fails when the print is very dark or very light.
- **RISKY**: fails even a slightly bad print. Use wider paper or less data.

It needs a QR reader: `pip install "rtlprint[check]"`. It's a simulation, not your printer, so a real print is still the final test.

</details>

<details>
<summary><b>Saudi e-invoice QR (ZATCA)</b></summary>

```python
r.zatca_qr(
    seller="مقهى النخلة",
    vat_number="300123456700003",
    timestamp="2026-12-05T13:30:00",    # date and time as on the invoice, no zone
    total="48.50",                      # with VAT
    vat="6.33",
)
```

This builds the Base64 TLV text that ZATCA describes for the QR code (tags 1 to 5), with the lengths counted in UTF-8 bytes so Arabic names come out right. It stops you, with a message, when the VAT number isn't 15 digits, the time isn't ISO 8601, an amount has more than 2 decimals or a thousands comma, or the text is too long. It never rounds an amount for you: the QR holds exactly the amount you passed in.

For phase 2 pass `invoice_hash=`, `signature=` and `public_key=` (and `ca_signature=` on simplified invoices) from your own signing step: the hash and the XML `SignatureValue` as their Base64 text, the public key and the certificate's signature as DER bytes.

To read a QR text back, for example one you scanned off a receipt:

```python
from rtlprint import zatca

text = zatca.encode("Palm Cafe", "300123456700003", "2026-12-05T13:30:00", "48.50", "6.33")
zatca.decode(text)   # {'seller': 'Palm Cafe', 'vat_number': '300123456700003', ...}
```

**Checked against ZATCA:** a test simplified invoice with a QR built by `zatca.encode` passed ZATCA's Integration Sandbox (the test server for developers), and `zatca.encode` rebuilds the QR of ZATCA's newest SDK (3.4.9) byte for byte. Both QRs are in the tests; the details are in [DESIGN.md](DESIGN.md#checked-with-zatca-9-dec-2026).

**Which QR for which invoice.** `zatca_qr` makes the QR of a *simplified* (B2C) invoice with tags 1 to 5. A phase 2 simplified invoice must carry tags 1 to 9, and tags 6 to 9 come from the signing step of your own e-invoicing system. A *standard* (B2B) invoice is different: ZATCA must clear it before the buyer gets it, and ZATCA makes its QR text during clearance (tags 1 to 8). You don't build that one, you draw the text ZATCA returns, as it is: `r.qr(text_from_zatca)`, or `{"qr": "..."}` in a template. Read from ZATCA's guidelines (version 2, Nov 2022) and checked on the 20 sample invoices of ZATCA's own SDK 3.4.9: the standard ones (type code 01) all have tags 1 to 8, the simplified ones (type code 02) all have tags 1 to 9. RtlPrint decodes such a QR and draws it as given; the scan-check rated ZATCA's own 528-character standard sample SAFE on 58 mm and 80 mm paper. A standard invoice's legal form is an XML or PDF/A-3 file, so a thermal print is only a visual copy. Not done: clearance and signing, and a standard invoice layout (buyer name, buyer VAT number, address).

**This is a helper, not a certified ZATCA solution.** It doesn't sign invoices or talk to ZATCA, and ZATCA's live system checks more than its sandbox. Check your own invoices with ZATCA's tools before you go live.

</details>

## JSON and the command line

Write the receipt as JSON, from any language:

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

`rtlprint guide` prints the full template format. `rtlprint check receipt.json` runs the QR scan check. `rtlprint totals reading.json` checks that the numbers of a receipt add up (items, VAT, total, change). In Python, `rtlprint.load("receipt.json")` or `rtlprint.from_dict(data)` gives you a `Receipt`.

If something is wrong, you get every problem at once, each with where it is and how to fix it:

```text
rtlprint: 3 problems in the template:
- lines[0] needs exactly one of title, text, row, total, divider, space, logo, qr, zatca_qr; got 'txt' (did you mean 'text'?)
- lines[1]: scale 0 makes the text 0 dots tall; on this paper use a scale from 0.38 to 10.6 (text from 10 to 276 dots)
- lines[3]: space must be 0 or more, not -4
```

Numbers can come as text (`"1.5"`) and `true`/`false` can be in quotes, the way forms and n8n often send them. Anything unclear is refused, never guessed.

**Templates from someone else** (a webhook, a form, an AI agent): use `from_dict(data, allow_files=False)`. Then a logo must be `data:image/png;base64,...` text, and the template can't make RtlPrint open files on your machine. Or pass a folder, `allow_files="logos/"`, to allow only the files in it.

## AI assistants (MCP server)

RtlPrint comes with an [MCP](https://modelcontextprotocol.io) server. Your assistant writes the receipt and gets back **a picture of it**, plus a clear list of any mistakes to fix, then saves the file for the printer. Ask something like *"make a 58 mm receipt for my bakery in Arabic and English with a VAT QR code"*.

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). Then, in Claude Code:

```bash
claude mcp add rtlprint -- uvx --from "rtlprint[mcp]" rtlprint-mcp
```

<details>
<summary><b>Codex, VS Code, Claude Desktop, Gemini CLI, Antigravity, Cursor and others</b></summary>

Most clients read the same JSON block. Put it in the client's MCP settings file:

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

| Client | File |
|---|---|
| Claude Desktop | `claude_desktop_config.json` (Settings > Developer > Edit Config) |
| Claude Code, VS Code Copilot | `.mcp.json` in your project |
| Gemini CLI | `~/.gemini/settings.json` |
| Antigravity | `~/.gemini/config/mcp_config.json` |

Cursor and other clients: add a stdio server with the same `command` and `args`; their own docs say which file.

Codex uses TOML, in `~/.codex/config.toml`:

```toml
[mcp_servers.rtlprint]
command = "uvx"
args = ["--from", "rtlprint[mcp]", "rtlprint-mcp"]
```

Or add it from the command line: `codex mcp add rtlprint -- uvx --from "..." rtlprint-mcp` (Codex), `agy mcp add rtlprint -- ...` (Antigravity), with the same `--from` text as above.

Without uv: `pip install "rtlprint[mcp]"` and use the command `rtlprint-mcp` (`rtlprint mcp` starts the same server).

</details>

What your assistant can do:

| Tool | What it does |
|---|---|
| `receipt_guide` | reads the template format and a full Arabic + English example |
| `render_receipt` | template in, **picture of the receipt** out; every mistake listed with its fix |
| `save_receipt` | saves `name.png` and `name.bin` (the printer bytes) |
| `check_receipt` | checks the QR codes will still scan after printing |
| `check_totals` | checks that numbers read from a receipt or a photo add up, so a misread digit shows |
| `decode_zatca_qr` | reads a Saudi e-invoice QR text back into its fields |

Two optional settings (environment variables): `RTLPRINT_OUTPUT_DIR` is where files are saved (default `~/rtlprint-receipts`; it never overwrites a file). `RTLPRINT_LOGO_DIR` is a folder of logos your assistant may use by name. Without it the server opens no files at all, and a logo has to come as `data:` text. In the JSON block, add for example `"env": {"RTLPRINT_LOGO_DIR": "C:/shop/logos"}`.

### Try it: a receipt from words

A shop owner writes this to an AI assistant that has the RtlPrint server:

> I have a small dates shop in Madinah. Please make me a receipt for my 80 mm printer, in Arabic and English, with the Saudi e-invoice QR code.
>
> - Shop: تمر المدينة (Tamr Al Madina)
> - VAT number: 399999999900003
> - Today, 9 Dec 2026, 2:20 pm
> - The customer bought:
>   - 1.5 kg Ajwa dates (عجوة) at 95.00 per kg
>   - 2 kg Sukkari dates (سكري) at 40.00 per kg
>   - 1 Arabic coffee (قهوة عربية) at 35.00
> - The prices already include 15% VAT.
> - Please thank the customer at the bottom.

![On the left, the shop owner's request in English with Arabic names. On the right, the Arabic and English receipt made from it, with an item table, VAT lines and a Saudi e-invoice QR code.](docs/images/demo-from-words.png)

[`examples/from-words`](examples/from-words) has the request ([`brief.md`](examples/from-words/brief.md)), the template that came out ([`receipt.json`](examples/from-words/receipt.json)) and the picture ([`receipt.png`](examples/from-words/receipt.png)). To watch the assistant's side of it, run the demo. It needs no AI model and no internet once it is installed:

```bash
git clone https://github.com/ahsanishaq721/rtlprint
cd rtlprint
pip install ".[mcp]"
python examples/from-words/demo.py
```

[`demo.py`](examples/from-words/demo.py) starts the real `rtlprint-mcp` server over stdio, the way Claude, Codex and Cursor do. It sends three first drafts with mistakes that are easy to make (a wrong option, a VAT number one digit short, a time in the wrong format, the wrong riyal sign) and prints the server's real answers. Then it sends the final template, checks that the QR code will scan, and saves `tamr-al-madina.png` and `tamr-al-madina.bin`.

The drafts are written by hand for the demo. The final template was written by Claude Code from the request, following the [agent skill](#agent-skill). The shop, the VAT number and the prices are made up. This shows the picture and the printer bytes, not a printed receipt: it hasn't been tested on a real printer yet.

### Try it: a receipt from a photo

Have an old paper receipt? Your assistant can make the same one for your new printer.

1. [Add the RtlPrint server](#ai-assistants-mcp-server) to an assistant that can look at pictures.
2. Give it a clear photo of the receipt and write: *"Make this receipt for my 58 mm printer, in Arabic and English. Check the numbers with check_totals. Tell me what you can't read, don't guess it."*
3. Answer its questions about what it couldn't read.
4. Look at the picture it makes, compare it with your paper, then print the `.bin` file.

**Why `check_totals`?** In a photo a 6 can look like an 8. The numbers on a receipt must add up, so a wrong digit usually breaks a sum, and `check_totals` names the line:

![Before: a first reading of the photo where a 6 was read as 8 and a faded amount was guessed as 47.00, and check_totals reports 3 wrong sums. After: the owner confirmed the amount, and check_totals reports 10 fine, 0 wrong.](docs/images/check-totals.png)

You can run the same check without an AI. Write the numbers in `reading.json` (`null` for a number you can't read):

```json
{
  "items": [
    {"name": "Milk", "qty": 2, "price": "6.50", "amount": "13.00"},
    {"name": "Water", "qty": 8, "price": "1.50", "amount": "9.00"}
  ],
  "total": "22.00", "paid": "50.00", "change": "28.00"
}
```

```bash
rtlprint totals reading.json
```

The answer starts like this. The water was 6 bottles, not 8:

```console
Receipt arithmetic: 3 fine, 1 wrong, 0 to confirm.
OK       item 1 (Milk): 2 x 6.50 = 13.00
MISMATCH item 2 (Water): 8 x 1.50: worked out 12.00, printed 9.00; a digit in the quantity, the price or the amount was probably misread
```

VAT is 15% unless you set `vat_rate`. Service charge, discount, rounding and money without decimals work too: `rtlprint guide` lists every key.

#### A full example

A shop owner sends a photo of the receipt their old cash register prints, and writes:

> This is a photo of the receipt my old cash register prints (photo.jpg). I bought a new 58 mm Bluetooth printer.
>
> Please make the same receipt for it, in Arabic and English, as a Saudi simplified tax invoice with the e-invoice QR code. Use the same sale as the example: the same items and the same cash paid, but today's date and time (9 Dec 2026, 7:05 pm).
>
> The paper is old and some of it is hard to read. Tell me what you could not read, and do not guess it.

![On the left, a photo of an old paper receipt with a coffee stain over the VAT number and a faded amount. On the right, the new Arabic and English receipt with the same items, a simplified tax invoice title and a Saudi e-invoice QR code.](docs/images/demo-from-photo.png)

The assistant could not read two things: a coffee stain covers 5 digits of the VAT number, and the amount of one line has faded. It asked, and the owner answered:

> - The VAT number is 399999999900003.
> - Yes, the rice is 41.00.
> - The next receipt number is 000418.

Run it yourself. It needs no AI model and no internet once it is installed:

```bash
git clone https://github.com/ahsanishaq721/rtlprint
cd rtlprint
pip install ".[mcp]"
python examples/from-photo/demo.py
```

<details>
<summary><b>What happens in each step, and what is staged</b></summary>

1. The assistant writes down only what it can read ([`reading.json`](examples/from-photo/reading.json)). The rest stays empty and goes on a list.
2. `check_totals` checks quantity times price, the lines against the total, the VAT, and cash minus total. A value that was not read is listed as missing, never filled in.
3. The owner answers ([`owner-reply.md`](examples/from-photo/owner-reply.md)). The VAT number must fit the digits that could be read (3999999, then 5 hidden, then 003). A wrong digit under the stain would still fit, so those 5 digits are the owner's word.
4. The sums are checked again, and only then the receipt is drawn, scan-checked and saved. Its date, time and number belong to the new sale: never copy the old date into a QR code.

[`demo.py`](examples/from-photo/demo.py) runs steps 2 to 4 against the real `rtlprint-mcp` server. It first sends a **staged** reading with two mistakes (a 6 read as an 8, and the faded amount guessed as 47.00) to show what `check_totals` says about them.

- [`photo.jpg`](examples/from-photo/photo.jpg) is **made up**: no camera and no real shop. [`make_photo.py`](examples/from-photo/make_photo.py) draws it from [`truth.json`](examples/from-photo/truth.json) and adds the paper, stain, fade, tilt, shadow and noise.
- [`reading.json`](examples/from-photo/reading.json) is what Claude Code wrote after looking at the photo. The same session also wrote the sample, so this is not a blind test. The tests compare the reading with `truth.json`: every value read is right, the two hidden ones are listed, and the hidden digits appear nowhere in the reading. Try it with a photo of your own receipt.
- The staged first reading and the owner's answers are written by hand for the demo.

</details>

<details>
<summary><b>Tested on 25 real receipt photos</b></summary>

The sample above is made up, so the check was also tried on 25 real receipts from two open datasets, CORD-v2 (phone photos) and SROIE (scans). Six of them were made worse on purpose: blurred, faded, noisy and tilted.

| What we checked | Result |
|---|---|
| Numbers Claude Code read, compared with the datasets | all the same; what it could not read was left empty |
| A wrong digit put in on purpose, on the 19 receipts where everything could be read and adds up | 634 tries on numbers that another number can check, all caught |
| Receipts that `check_totals` still calls wrong | 1 of 25: the shop worked out its VAT before a discount, a rule the check does not know |

**What it can't catch:** a difference of a cent or so (shops round too), a wrong quantity when no unit price is printed, a wrong cash amount when no change is printed, and a wrong number that happens to fit the sums. One case of that last kind: two items with the same price and their quantities swapped. If the receipt prints line totals, the check sees it. If it prints none, leave the amounts as `null` and the check says "to confirm". It only passes when someone fills in the line totals from quantity times price.

**Not tested:** real Arabic or Saudi receipts (these are Indonesian and Malaysian), other AI models, and a print on paper. One model read each photo once, so this is not a score for how well an AI reads photos.

The photos are not in this repository, only the numbers. Sources, licences and method: [`tests/real_photos`](tests/real_photos/README.md).

</details>

## Agent skill

[`skills/rtlprint`](skills/rtlprint/SKILL.md) is an [Agent Skill](https://agentskills.io). It teaches your coding assistant to make good receipts: get the real facts first and never invent a VAT number, do the money math in code, render and look, and follow the ZATCA QR rules. It also has right-to-left rules for Android apps. It works with or without the MCP server.

Copy the folder `skills/rtlprint` into your tool's skills folder:

| Tool | In your project | For all your projects |
|---|---|---|
| Claude Code | `.claude/skills/rtlprint` | `~/.claude/skills/rtlprint` |
| Codex | `.agents/skills/rtlprint` | `~/.agents/skills/rtlprint` |
| Gemini CLI | `.agents/skills/rtlprint` | `~/.gemini/skills/rtlprint` |
| Antigravity | `.agents/skills/rtlprint` | `~/.gemini/config/skills/rtlprint` |
| VS Code Copilot | `.github/skills/rtlprint` | `~/.copilot/skills/rtlprint` |

Gemini CLI can install it straight from GitHub:

```bash
gemini skills install https://github.com/ahsanishaq721/rtlprint.git --path skills/rtlprint
```

## Questions

**Why a picture and not text?** A printer that prints text uses its own built-in fonts, and for Arabic that often means letters that don't join and lines in the wrong order. A picture doesn't depend on the printer's fonts at all: RtlPrint does the Arabic work on your computer and the printer only prints dots.

**Will it work with my printer?** It should work with ESC/POS receipt printers. RtlPrint sends the picture with the ESC/POS raster command `GS v 0`, the same command python-escpos uses for pictures by default. It hasn't been tested on real printers yet. If you try it, [please report](https://github.com/ahsanishaq721/rtlprint/issues/new?template=2-printer-report.yml), whether it worked or not.

**Does it need the internet or any system libraries?** No. The fonts (Noto Naskh Arabic and Noto Sans) are inside the package, and HarfBuzz and FreeType come inside their Python wheels.

**Can I use it in a paid product?** Yes. The code is MIT and the fonts are under the SIL Open Font License.

**What about the new Saudi riyal sign?** The bundled font draws it (U+20C1). Write it as `"\u20c1"` in code. If your text has U+20C0 by mistake (the som sign, which looks close), you get a `LookalikeWarning`.

## Not done yet

- A tested print on real printers
- Reading photos with more than one model, and Saudi or Arabic receipts: one made-up photo and 25 real Indonesian and Malaysian ones were read by the same model, once ([details](tests/real_photos/README.md))
- Standard (B2B) invoices: no layout with the buyer's details, no clearance or signing
- Breaking very long words across lines (a word wider than the paper is cut off, [#3](https://github.com/ahsanishaq721/rtlprint/issues/3)), and the bidi control characters (LRI, RLI and the rest)
- A Kotlin version for Android apps

## Contributing

Bug reports, printer reports and pull requests are welcome. Start with [CONTRIBUTING.md](.github/CONTRIBUTING.md). For help, see [SUPPORT.md](.github/SUPPORT.md). For security problems, see [SECURITY.md](.github/SECURITY.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md), and [DESIGN.md](DESIGN.md) explains how the code works and why.

Run the tests:

```bash
pip install -e ".[dev]"
pytest
```

The tests draw QR codes and scan them back with a real QR reader, compare the example receipt with a saved image pixel by pixel, and throw junk values (empty, negative, huge, wrong type) at every option of every line type to make sure you get a clear error, never a crash.

## Related projects

- [python-escpos](https://github.com/python-escpos/python-escpos) talks to the printer (USB, Bluetooth, network).
- [khatt](https://github.com/DrEssam97/khatt) draws correct Arabic text in Python for any picture, and its `receipt_image` makes a simple receipt: lines of text, or an item and its price. RtlPrint is for receipts that need more, like extra columns, a JSON template, QR codes or an AI assistant.

## License

The code is under the [MIT License](LICENSE). The fonts in `src/rtlprint/fonts/` are Noto fonts under the SIL Open Font License 1.1; their licence files are next to them.
