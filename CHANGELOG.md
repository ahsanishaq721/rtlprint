# Changelog

All notable changes to RtlPrint are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). Before 1.0, any release may change the API.

## [Unreleased]

### Added

- A release also lists the MCP server in the official MCP Registry
- Tests and README for one limit of `check_totals`: two quantities swapped between items with the same price are caught when the receipt prints line totals, and pass when the line totals are filled in from quantity times price
- A test for a long mixed Arabic and English line with numbers that wraps on 58 mm paper (stays inside the paper)

## [0.1.0] - 2026-12-14

The first release.

### Added

- `Receipt`: title, text, rows with 2 or more columns, totals, dividers, blank space, at 58 mm, 80 mm or any width in dots
- Arabic shaping with HarfBuzz, and a receipt-sized part of the Unicode bidi algorithm, so numbers, prices and VAT numbers stay readable inside Arabic lines
- Bundled fonts: Noto Naskh Arabic (with the new Saudi riyal sign, U+20C1) and Noto Sans
- Output as a 1-bit image, a PNG, and ESC/POS raster bytes (`GS v 0`)
- JSON templates, and the `rtlprint` command: `render`, `check`, `totals`, `zatca-qr`, `zatca-decode`, `guide`
- Logos, resized to printer dots before dithering
- QR codes sized for thermal paper, and `check()`: will the QR still scan after a cheap print?
- Saudi e-invoice (ZATCA) QR helper: `zatca_qr()`, `zatca.encode()`, `zatca.decode()`
- Clear errors for bad input: every template problem at once, with "did you mean" hints; `allow_files` for templates from someone else; `LookalikeWarning` for U+20C0
- MCP server `rtlprint-mcp` for AI assistants, with a picture of the receipt in every answer
- Agent skill in `skills/rtlprint`
- `rtlprint mcp` starts the MCP server too, and `server.json` describes it for the official MCP Registry
- Demo `examples/from-words`: a shop owner's request, the receipt made from it, and `demo.py`, which runs the real MCP server offline and shows an assistant fixing its drafts from the server's errors
- `check_totals` (also `rtlprint totals` and the MCP tool): checks that the numbers read from a receipt add up (quantity x price, the lines against the total, the VAT split, paid minus total = change), so a misread digit from a photo is named; a value that could not be read is listed as missing and never filled in
- `check_totals` now handles real receipts: `decimals: 0` for whole-amount money, `service`, `discount`, `rounding`, `vat_on_service`, a unit price before VAT, receipts with no VAT, a dot used as a thousands mark (explained, not just refused), and a candidate for an unread total, price or rounding line
- `tests/real_photos`: 25 real receipt photos (CORD-v2 and SROIE, CC BY 4.0; six made worse on purpose) as numbers only, with their licences, and `tests/test_real_photos.py`: readings equal the datasets' numbers, the verdict of every case, the number worked out for an unreadable one equals the truth, and wrong digits are caught
- Release workflow (`.github/workflows/release.yml`): a `v*` tag builds the package, checks it, runs every test against the installed wheel, publishes to PyPI by trusted publishing (no stored token; a maintainer approves each upload) and makes the GitHub release from the CHANGELOG; "Run workflow" does a dry run to TestPyPI. How to release: CONTRIBUTING.md
- `tools/check_dist.py`: stops a wheel without the fonts, the guide or the licences, an sdist carrying local notes or caches, a PyPI README with links that only work inside the repository, and a release tag that does not match the version or has no CHANGELOG section
- Demo `examples/from-photo`: a made-up photo of an old paper receipt (a coffee stain over the VAT number, one faded amount), what Claude Code read from it, the owner's answers, the new receipt, a before and after picture of the check (`docs/images/check-totals.png`), and `demo.py` over the real MCP server

### Changed

- The README on PyPI gets full GitHub links and pictures (pinned to the release tag) instead of repository paths, which PyPI cannot follow; GitHub's note box becomes a bold "Note" (`hatch_build.py`). A link to a missing file stops the build
- CI tests Python 3.10, 3.11, 3.12, 3.13 and 3.14 on Linux and 3.10 and 3.14 on Windows, and a new `package` job builds the wheel and runs every test against it; actions are pinned to a commit, and a newer push cancels the older run
- Package details: Development Status Alpha, the Python versions, Point-Of-Sale topic, and links to the guide, the changelog and the source
- The guide, skill and MCP schema describe the new `check_totals` keys; a MISMATCH now says to look at the photo again and that a receipt may follow a rule of its own
- The guide and skill now say how to copy a receipt from a photo, that `zatca_qr` in a template makes tags 1 to 5 only, how a standard (B2B) invoice's QR differs (ZATCA makes it at clearance, tags 1 to 8: draw the text it returns with `qr`), and that `2 x 6.50` in one cell of an `rtl` receipt prints as `x 6.50 2`
- The MCP server no longer logs every refused template on stderr (log level `WARNING`)
- The guide, skill, README and `zatca.encode` docs now give the ZATCA QR time as the invoice's date and time with no zone (`2026-12-09T14:20:00`), as ZATCA's SDK 3.4.9 writes it; UTC with `Z` is accepted too; never the local time with `Z`. `encode` docs say how tags 6 to 9 are laid out

### Checked

- ZATCA's own SDK 3.4.9 samples: the 20 sample invoices carry QR tags 1 to 8 (standard, type code 01) or 1 to 9 (simplified, type code 02); `zatca.decode` reads both, and `qr()` draws ZATCA's standard-invoice QR text as given (rated SAFE on 58 mm and 80 mm by the scan-check)
- ZATCA's Integration Sandbox passed (REPORTED / PASS) a test simplified invoice whose QR was built by `zatca.encode`, and `encode` rebuilds the QR of ZATCA's newest SDK (3.4.9) byte for byte; both QRs are now tests. A test, not a certification. ZATCA's older SDK 3.0.8 lays the QR out differently; the sandbox and 3.4.9 both refused its QR

### Known limits

- Not tried on a real printer yet
- A single word wider than the paper is cut off ([#3](https://github.com/ahsanishaq721/rtlprint/issues/3))

[Unreleased]: https://github.com/ahsanishaq721/rtlprint/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/ahsanishaq721/rtlprint/releases/tag/v0.1.0
