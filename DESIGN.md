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
- **Text is thresholded, logos are prepared.** Text goes through a plain threshold; logos have their own path (`logo.py`, section Logos).

## Input checks (`_args.py`, `template.py`)

Receipts are written by people, n8n flows and AI agents, so a bad value is normal input, not a rare accident. The rules:
- **Every bad argument is a `ValueError` at the call** that names the argument, what it got and what works. Nothing bad reaches Pillow, HarfBuzz or FreeType, so nobody sees a traceback from deep inside them (before: a text `scale` or a negative `line_spacing` crashed inside the drawing code).
- **No silent wrong print.** `"bold": "false"` used to print bold (any non-empty text is truthy); now `true`/`false`, with or without quotes, mean what they say and anything else is refused. `True` is never a number or a text (`{"text": true}` used to print "True").
- **Forgiving where the meaning is clear:** numbers written as text (`"1.5"`), `"80 MM"`, `"RTL"`. Not where it is not: a logo `width` of `"50"` could be 50 dots or 50%, so it is refused.
- **Limits that come from the paper, not round numbers:** text from 10 dots (about 1.2 mm at 203 dpi, smaller does not read) to half the printable width; `line_spacing` 0.8 to 3; a whole receipt at most 40 million pixels (about 8.7 m of 80 mm paper), checked before any memory is taken. A tall logo is checked from its shape before it is resized (a 10 x 20,000 picture took 10 s and gigabytes before; now it fails at once).
- **Templates list every problem at once** (`TemplateError.errors`), each starting with where it is (`lines[3].scale`), with "did you mean" for typos. An agent fixes everything in one round instead of one error per try. Lines are only checked once the paper and font size are valid, because their checks depend on them.
- **`allow_files=False`** for templates from someone you do not fully trust (a webhook, an AI agent): a logo must then be `data:` text, so the template cannot make the library open a file on the machine. `load()` and the CLI keep files allowed (your own templates).
- **Lookalike characters warn (`LookalikeWarning`):** U+20C0 is the SOM SIGN; the Saudi riyal sign is U+20C1. A real POS app shipped the wrong one, drawn by a custom font, so text drawn with any other font shows the som sign. It is a warning, not an error: U+20C0 is right on a Kyrgyz receipt.

Checked by `tests/test_inputs.py`: the mistakes above, junk values (None, true, NaN, -1, 1e9, lists, empty text) in every option of every line kind (only a `TemplateError` or a valid receipt may come out), and 8 bugs put in on purpose (all caught).

## MCP server (`mcp_server.py`, `guide.md`)

- **Official SDK, stdio only.** `mcp` (the Python SDK, v2, `MCPServer`) is an optional extra, so the library stays small. stdio is the one transport every client runs (Claude Code and Desktop, Codex, Cursor, VS Code, Gemini CLI, Antigravity); nothing else is printed on stdout (the SDK points fd 1 at stderr while serving, and a test reads the raw stdout to prove only JSON-RPC lines come out).
- **Built for every client, not one:** tool names are plain `lower_case` (Gemini CLI renames other characters and cuts `mcp_<server>_<tool>` at 63); input schemas have no `anyOf`/`oneOf`/`$ref` (Gemini strips or rejects some JSON Schema features, Claude Code flattens root `anyOf`); the server instructions are under 512 characters (Codex keeps only those). The template schema is a loose object on purpose: the exact rules live in `receipt_guide` and the error messages, which every client passes to the model.
- **The model sees the receipt:** `render_receipt` returns a PNG image block plus a text line (size and warnings). Clients that do not show images still get the text.
- **Errors are tool results, not protocol errors** (`isError: true`, as the spec asks), with the whole list of template problems, so the model fixes everything and calls again. A template sent as JSON text is accepted too (some clients do that).
- **Safe by default:** the server opens no files unless `RTLPRINT_LOGO_DIR` names a folder (then only files inside it; `..` and links out are refused). `save_receipt` writes only into `RTLPRINT_OUTPUT_DIR` (default `~/rtlprint-receipts`), cleans the name to `[A-Za-z0-9_-]`, and never overwrites (adds `-2`, `-3`). No network, no printing: sending bytes to a printer is the user's step. Tool annotations say which tools are read-only.
- **`guide.md` is the one owner of the template format for AI assistants** (the `receipt_guide` tool and the `rtlprint://guide` resource both serve it; a test renders every example in it).
- Not done: printing to a network printer from the server (a side effect we cannot test without a printer), the MCP Registry entry (needs PyPI first: the registry starts PyPI packages with `uvx <package>`, and how to point that at `rtlprint-mcp` with the `[mcp]` extra was not checked).

## Demo (`examples/from-words`)

- **What it shows:** the "receipt from words" path end to end: `brief.md` (a shop owner's request), `receipt.json` (the template Claude Code wrote from it, following the skill), `receipt.png`, and `demo.py`, which starts the real `rtlprint-mcp` over stdio and plays an assistant's session: three staged first drafts, the server's real answers, the final template, the scan-check, the save. No model is called, so it costs nothing and gives the same result every time.
- **Honest about what is staged:** the three drafts are written by hand and say so in the file, the README and the output; the final template is the one Claude Code wrote. The README never says a model ran inside the demo.
- **Checked, not trusted (`tests/test_demo.py`):** prices, quantities, subtotal, VAT and total are recomputed from `brief.md` with `Decimal` (prices include 15% VAT, subtotal = total / 1.15 rounded, VAT = total - subtotal) and compared with the template and the QR fields; the QR time is the shop's 14:20 as on the invoice, no zone (`2026-12-09T14:20:00`, see ZATCA below); each staged draft must get the exact answer the README describes and be one fix away from the final; the whole script runs as a subprocess; the README quotes the brief word for word. `receipt.png` carries a fingerprint of the template (PNG text `template-sha256`, written by `docs/make_images.py`) because a one-word edit moves only 0.18% of the pixels, under the 0.2% a pixel comparison allows. 10 bugs put in on purpose, all caught.
- **Found while building it:** the file-writing tool turned `⃁` into the real sign in two new files again (a test now keeps these files on escapes); the MCP server logged every refused template on stderr, which clients show as noise (now `log_level="WARNING"`, with a test on the raw stderr). Looking at the picture showed `1.5 kg` printing as `kg 1.5` in an Arabic line and `Arabic coffee` wrapping to a second line: the template now uses `كجم` and a wider first column.
- Not verified: the demo inside a real assistant that writes its own drafts (no model call was made: credit); a printed receipt. ZATCA's sandbox passed a QR built the same way for a test invoice (below), not this receipt's QR: its VAT-inclusive numbers cannot form a valid invoice under the line rules.

## Checked with ZATCA (9 Dec 2026)

Three checks, strongest first: ZATCA's Integration Sandbox (ZATCA's own server), ZATCA's newest SDK 3.4.9, and the older SDK 3.0.8. The sandbox and 3.4.9 agree on everything that matters; 3.0.8 is out of date and wrong on the QR. Rule kept: what the sandbox and the newest SDK both accept.

| QR case (same test invoice, 14:20 Riyadh) | Sandbox | SDK 3.4.9 | SDK 3.0.8 |
|---|---|---|---|
| Tags 6-9 as below, time `14:20:00` (no zone) | PASS | PASS (and writes this itself) | refused |
| Same, time `11:20:00Z` (UTC) | PASS | PASS | refused |
| Same, time `14:20:00Z` (local with Z) | warning KSA-25 | PASS | PASS |
| Tag 7 as raw bytes | refused | refused | not tried |
| 3.0.8's own layout (public key in tag 7) | refused | refused | PASS |
| Wrong VAT in the QR | PASS (not caught) | PASS (not caught) | refused |
| Wrong total in the QR | not tried | refused | refused |

### ZATCA's Integration Sandbox

- **Tool:** the developer portal's Integration Sandbox (release 2.1.1), server `gw-fatoora.zatca.gov.sa/e-invoicing/developer-portal`, test OTP `123345` and header `Accept-Version: V2`, all from ZATCA's public Swagger page. No account: the sandbox issues test certificates that ZATCA says cannot be used in the real system. All data made up (VAT 399999999900003).
- **Done:** a test CSR made offline by the SDK, sent to `POST /compliance` (certificate ISSUED); the test invoice signed with that certificate; RtlPrint QRs put in and each sent to `POST /compliance/invoices`.
- **Passed (REPORTED / PASS):** a QR built with `zatca.encode`: tag 6 the invoice hash as Base64 text, tag 7 the XML `SignatureValue` as Base64 text, tag 8 the certificate's public key (DER, 88 bytes), tag 9 the certificate's signature (DER). Time `2026-12-09T11:20:00Z` (the 14:20 Riyadh invoice in UTC), and also `2026-12-09T14:20:00` (local, no zone). That QR is now `tests/test_zatca.py`.
- **Refused or warned:** the local time with a `Z` (`14:20:00Z`): REPORTED with warning KSA-25, "Time on QR Code does not match with Invoice Issue Time ... kindly use the latest version of SDK". Tag 7 as raw signature bytes: NOT_REPORTED. The QR from SDK 3.0.8 itself: NOT_REPORTED, because 3.0.8 puts the public key in tag 7 (and other values in 8 and 9), so public key, signature and certificate signature all "do not match".
- **Fixed after it:** the guide, skill, README, `encode` docs and the demo had been changed the same morning to "the local time as written with `Z`" because SDK 3.0.8 asked for that; the sandbox warns on exactly that. They now say: the date and time as on the invoice with no zone (what SDK 3.4.9 writes), UTC with `Z` accepted too, never local with `Z`. The bakery picture keeps its committed `06:15:00Z` (UTC, accepted).
- **Not caught by the sandbox:** a wrong VAT amount in the QR (33.44 instead of 33.45) still came back PASS, and SDK 3.4.9 passes it too. Neither compares the QR's VAT with the invoice; check it yourself (RtlPrint's `check_receipt` and the demo tests do).

### ZATCA's SDK 3.4.9 (newest)

- **Tool:** `zatca-einvoicing-sdk-Java-238-R3.4.9.zip` from the developer portal's version history (sha256 `587492220afd6666...`), run with JDK 11 straight from the jar (its `install.bat` empties the user PATH with `SETX PATH ""`, so it was not run). Its KSA rule file has the old name (`20210819_...`) but different contents from 3.0.8's.
- **Done:** signed the same test invoice; its QR decodes with `rtlprint.zatca.decode` and `encode` rebuilds it **byte for byte**, and equals what RtlPrint built for the sandbox (same layout). Now `tests/test_zatca.py`. It writes the time as IssueDate `T` IssueTime with no zone. The files the sandbox judged, validated by 3.4.9: the same verdicts, except it does not warn on local time with `Z` (the sandbox is stricter there).
- **Packaging fault, not RtlPrint:** 3.4.9's bundled test private key does not belong to its bundled test certificate (checked with `cryptography`), so anything it signs with them, its own sample invoice included, fails its SIGNATURE stage ("wrong signature Value"). With the sandbox's test certificate and our key, every stage passed.

### ZATCA's SDK 3.0.8 (older)

- **Tool:** ZATCA's E-Invoice Java SDK 3.0.8 (`zatca-envoice-sdk-203.zip` from ZATCA's DownloadSDK page, rule files dated 2021-08-19), run with JDK 11. It has no QR-only command (its old manual's `validateqr` is gone); it validates invoice XML, and for a simplified invoice that includes the QR against the invoice.
- **Done:** a made-up simplified invoice (the demo's shop) signed with the SDK's test certificate; the SDK's own QR decodes with `rtlprint.zatca.decode` and `encode` rebuilds it byte for byte. That QR, put back into the invoice by RtlPrint, passes `-validate` (XSD, EN, KSA, QR, signature, PIH). Broken on purpose: VAT, total and seller name each fail with "does not match" (this SDK does compare the money fields).
- **Wrong in this SDK (shown by the sandbox above):** it writes the QR time as IssueDate + `T` + IssueTime + `Z` and refuses the correct UTC time ("timeStamp does not match"); its tags 7 to 9 are not laid out as the sandbox expects. Do not build QR codes from what 3.0.8 accepts.
- **Also seen:** a signed simplified invoice with only tags 1 to 5 makes the SDK stop with "failed to validate invoice - null" (no clear message): a phase 2 simplified invoice needs tags 6 to 9 from the signing step. This SDK's line rules compare doubles exactly (BR-KSA-50: line VAT = net x 15%; BR-KSA-51), so the demo receipt's numbers (prices that include VAT, 257.50) cannot form a valid invoice under this rule set; the SDK test used nearby amounts that pass (256.45). Whether 3.4.9 rounds here: not checked.

Not verified anywhere above: ZATCA's simulation and production systems, which need a real VAT-registered taxpayer's Fatoora account (ZATCA says production runs more checks than the sandbox); a real production certificate; standard (B2B) invoices and clearance; the demo receipt's own numbers as a full invoice.

## Agent skill (`skills/rtlprint`)

- Follows the Agent Skills specification (agentskills.io): `SKILL.md` with `name` (matches the folder) and a `description` that says what and when, body under 500 lines, references one level deep, loaded only when needed (`references/android-rtl.md` only for Android apps).
- It holds what an assistant gets wrong without it (best-practice rule: "add what the agent lacks"): inventing VAT numbers, mental money math, the riyal code point, `align: start` being the right side, a date line flipping in `rtl`, ZATCA field formats, and the render-look-fix loop.
- **One owner for the template format:** `src/rtlprint/guide.md`. The skill carries a byte-for-byte copy in `references/template.md` so it works without the package; `tests/test_skill.py` fails if they differ (after editing the guide: `cp src/rtlprint/guide.md skills/rtlprint/references/template.md`). The same tests check the frontmatter rules, links, and run every Python and JSON example in the skill.
- A check for private names reads a list kept OUTSIDE the repo (`RTLPRINT_DENY_WORDS`), so the names themselves are never committed.

## Logos

Steps, in this order, and why (`logo.py`):
1. **Transparency on white first.** Skipping it is the classic bug: a transparent PNG prints as a black box, because transparent pixels are black in the RGB data. A white logo on a transparent background would vanish on white, so when the picture would be blank and has transparency, its shape (the alpha channel) is printed instead.
2. **Grey, then stretch the contrast** (1% cut-off). A pale logo (light grey on white) would otherwise fall under the threshold and disappear.
3. **Resize to the final dot width (Lanczos) before making dots.** One picture pixel is one printer dot afterwards, nothing is resampled later, and the receipt image holds exactly the prepared dots (a test compares them). Dithering first and scaling after would turn the dot pattern into mush.
4. **Then dots.** `auto` decides flat artwork vs picture from the grey levels: grouped in 16 steps, if the 3 most common steps hold at least 75% of the pixels it is flat (a few solid colours with soft edges: measured 0.89 to 0.99 on a flat logo, a text logo and a white-on-transparent logo at widths 96 to 400, against 0.42 on a shaded sphere). Flat prints as a plain threshold, so a mid-tone green fill becomes solid black instead of a dotted screen (a first version only looked for near-black and near-white and dithered the green: found by looking at the output). Pictures get Atkinson (crisp, keeps contrast, forgets 1/4 of each error so flat areas stay clean); Floyd-Steinberg (Pillow's own) is the other choice. Atkinson is plain Python: about 0.6 s for a 560 x 560 picture, and `auto` only uses it for pictures.
5. **A blank result is an error at the `.logo()` call**, with the hint to try `invert=True`, so no paper is wasted.

Decisions: the logo is processed when `.logo()` is called (like `.qr()`), so mistakes show up at the call. Source can be a path, a PIL image, bytes, a file object or `data:` text, so n8n and AI agents can send a logo inside the JSON. A relative path in a template is looked up next to the template file. Input is limited to 40 million pixels. Not done: SVG (export a PNG), ordered (Bayer) dithering, gamma or "dot gain" correction for a particular printer: **none of the dither choices was compared with a real print.**

## QR codes

- **Bitmap, not the printer's own QR command.** `GS ( k` works differently per printer, cannot be previewed and cannot be tested. A drawn QR is the same everywhere and a test can scan it.
- **`segno` makes the matrix** (pure Python, no dependencies). `qr.py` chooses the size: whole dots per square (no blur), at most 6 dots a square, at least 1 square of white each side plus the paper margin, and a 4-square white band above and below. Level M by default; it drops to L only when that makes the squares bigger and they would otherwise be under 4 dots (bigger squares scan better than more repair data). Below 3 dots it warns (`QRTooSmallWarning`); it fails when the code cannot fit at all. Errors come at the `.qr()` call, not later at render time.
- **Scan-check (`check.py`).** `Receipt.check()` takes the finished picture and makes it worse in three ways (blur plus a high or low black/white cut-off, which stand for too much and too little ink; a mild pair and a harsh pair), then asks zxing-cpp to read every QR code. SAFE = survives all of it, TIGHT = survives the mild damage only, RISKY = fails a mild one. On our test data this separates the sizes cleanly: 2 dots fails, 3 dots is TIGHT, 4 dots and up is SAFE (checked with 25, 41 and 69 squares). The settings are our choice of plausible damage, **not measured on a printer**; the check says so in its output. zxing-cpp is an optional extra (`rtlprint[check]`) so the library itself stays small. Equal codes on one receipt are matched one to one, so a missing second copy is not hidden by the first. A soft-focus test was dropped because it never changed a verdict.
- **ZATCA text (`zatca.py`)** follows the "Electronic Invoice Security Features Implementation Standards" v1.2, section 4.1: tag and length one byte each, length in UTF-8 **bytes**, Base64, at most 700 characters, ISO 8601 time stamp. Three choices of ours: amounts are never rounded silently (more than 2 decimals is an error), a naive date-time is refused (the QR could be hours off), and tags 6 to 9 are passed through as given, because the standard (32 raw bytes for tag 6) and community samples (Base64 text) disagree and signing is not this library's job.
- **Test vector:** the "Bobs Basement Records" sample from the ZATCA community page (field values and lengths of tags 1 to 5), written out by hand in `tests/test_zatca.py`.

## Tests

`pytest` covers the bidi runs, shaping and font fallback, layout, ESC/POS bytes, template errors and the CLI. `tests/golden/cafe_ar_en_80mm.png` is the saved example receipt; the test allows 0.2% of pixels to differ (FreeType and HarfBuzz builds differ slightly). Breaking bidi on purpose changed about 13,800 pixels against a limit of about 800, so the golden test does catch real mistakes. Regenerate with `pytest --update-golden` only after a change you meant.

## Not verified

A print on a real printer. That also settles three open points: how logos (dithered photos, solid black areas) look and print on paper, since every logo check so far was made on screen; whether 3-dot QR squares scan from paper; and whether the scan-check's SAFE/TIGHT/RISKY matches paper (its damage settings are our guess, and it was only read back by zxing-cpp, not by phone cameras); the ZATCA validator on a QR we made (the SDK was not run; the format follows the standard's text and one community sample); tags 6 to 9 byte formats; whether the VAT-number rule "15 digits" holds for every taxpayer (the standard text read does not state it); Arabic readers' opinion of the layout (the author checked the picture, not a native reader); very long words without spaces; fonts other than the two bundled.
