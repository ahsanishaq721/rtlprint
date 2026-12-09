# Changelog

All notable changes to RtlPrint are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). Before 1.0, any release may change the API.

## [Unreleased]

The first release (0.1.0) is in progress. So far it has:

### Added

- `Receipt`: title, text, rows with 2 or more columns, totals, dividers, blank space, at 58 mm, 80 mm or any width in dots
- Arabic shaping with HarfBuzz, and a receipt-sized part of the Unicode bidi algorithm, so numbers, prices and VAT numbers stay readable inside Arabic lines
- Bundled fonts: Noto Naskh Arabic (with the new Saudi riyal sign, U+20C1) and Noto Sans
- Output as a 1-bit image, a PNG, and ESC/POS raster bytes (`GS v 0`)
- JSON templates, and the `rtlprint` command: `render`, `check`, `zatca-qr`, `zatca-decode`, `guide`
- Logos, resized to printer dots before dithering
- QR codes sized for thermal paper, and `check()`: will the QR still scan after a cheap print?
- Saudi e-invoice (ZATCA) QR helper: `zatca_qr()`, `zatca.encode()`, `zatca.decode()`
- Clear errors for bad input: every template problem at once, with "did you mean" hints; `allow_files` for templates from someone else; `LookalikeWarning` for U+20C0
- MCP server `rtlprint-mcp` for AI assistants, with a picture of the receipt in every answer
- Agent skill in `skills/rtlprint`
- Demo `examples/from-words`: a shop owner's request, the receipt made from it, and `demo.py`, which runs the real MCP server offline and shows an assistant fixing its drafts from the server's errors

### Changed

- The MCP server no longer logs every refused template on stderr (log level `WARNING`)
- The guide, skill, README and `zatca.encode` docs now give the ZATCA QR time as the invoice's date and time with no zone (`2026-12-09T14:20:00`), as ZATCA's SDK 3.4.9 writes it; UTC with `Z` is accepted too; never the local time with `Z`. `encode` docs say how tags 6 to 9 are laid out

### Checked

- ZATCA's Integration Sandbox passed (REPORTED / PASS) a test simplified invoice whose QR was built by `zatca.encode`, and `encode` rebuilds the QR of ZATCA's newest SDK (3.4.9) byte for byte; both QRs are now tests. A test, not a certification. ZATCA's older SDK 3.0.8 lays the QR out differently; the sandbox and 3.4.9 both refused its QR

[Unreleased]: https://github.com/ahsanishaq721/rtlprint/commits/main
