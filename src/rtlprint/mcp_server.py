"""RtlPrint as an MCP server: lets AI assistants (Claude, Codex, Cursor, VS Code, Gemini,
Antigravity, ...) draw Arabic + English receipts and see the result.

Run it:   rtlprint-mcp          (needs: pip install "rtlprint[mcp]")
Transport: stdio, the one every MCP client supports. Nothing is ever written to stdout except
the protocol itself.

Tools (all names use only letters and _, so every client accepts them):
  receipt_guide     the template format, rules and an example (read this first)
  render_receipt    template -> a picture of the printed receipt (read only)
  save_receipt      template -> PNG + ESC/POS printer bytes in the output folder
  check_receipt     will the QR codes still scan after a thermal print? (simulation)
  check_totals      does the arithmetic of a receipt add up? (catches a misread digit from a photo)
  decode_zatca_qr   read the text of a Saudi e-invoice QR code back into its fields

Safety: a template cannot make the server read files, except logos inside the folder named by
RTLPRINT_LOGO_DIR (if set). Files are written only into RTLPRINT_OUTPUT_DIR (default
~/rtlprint-receipts), with a cleaned name, and never overwrite an existing file.
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
import warnings
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Any

try:
    from mcp.server import MCPServer
    from mcp.server.mcpserver import Image
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    from pydantic import Field, WithJsonSchema
except ImportError as e:  # pragma: no cover - only without the extra
    raise SystemExit(
        f"rtlprint-mcp needs the MCP extra: pip install \"rtlprint[mcp]\" ({e})"
    ) from None

from . import __version__, totals, zatca
from .template import TemplateError, from_dict

GUIDE = files("rtlprint").joinpath("guide.md").read_text(encoding="utf-8")

# Codex keeps only the first 512 characters of these instructions: they must stand alone.
INSTRUCTIONS = (
    "RtlPrint draws receipts for thermal (ESC/POS) printers in Arabic + English (also Urdu, Persian), "
    "with correct joined letters, right-to-left lines, the Saudi riyal sign and ZATCA e-invoice QR codes. "
    "Call receipt_guide once for the JSON template format, then render_receipt to see the receipt, "
    "fix any errors it lists, and save_receipt when the user wants the files. From a photo, read only what "
    "you can, then call check_totals. Never invent VAT numbers, prices or shop details."
)

# A loose but helpful schema: no oneOf/anyOf/$ref, which some clients (Gemini) do not accept.
# The exact rules live in receipt_guide and in the error messages.
TEMPLATE_SCHEMA = {
    "type": "object",
    "description": (
        "The receipt as a JSON object: {\"paper\": \"80mm\", \"direction\": \"rtl\", \"lines\": [...]}. "
        "Each line has exactly one of: title, text, row, total, divider, space, logo, qr, zatca_qr. "
        "Call receipt_guide for the full format."
    ),
    "properties": {
        "paper": {"type": "string", "description": "\"58mm\" or \"80mm\" (default), or a width in dots"},
        "direction": {"type": "string", "enum": ["rtl", "ltr"], "description": "rtl for Arabic/Urdu (default)"},
        "font_size": {"type": "number"},
        "margin": {"type": "integer"},
        "line_spacing": {"type": "number"},
        "threshold": {"type": "integer"},
        "lines": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "description": "One line, e.g. {\"title\": \"...\"}, {\"row\": [\"Coffee\", \"12.50\"]}, "
                "{\"total\": [\"Total\", \"12.50\"]}, {\"divider\": \"dashed\"}, {\"qr\": \"https://...\"}",
            },
        },
    },
    "required": ["lines"],
}

READING_SCHEMA = {
    "type": "object",
    "description": (
        "What was read from a receipt: {\"items\": [{\"qty\": 2, \"price\": \"6.50\", \"amount\": \"13.00\"}], "
        "\"total\": \"13.00\", \"vat\": \"1.70\", \"subtotal\": \"11.30\", \"vat_rate\": \"15\", "
        "\"prices_include_vat\": true, \"paid\": \"20.00\", \"change\": \"7.00\"}. Numbers as text or numbers, "
        "a dot is a decimal point, never a thousands mark (43.636 meaning 43636: write 43636); null = printed but unreadable; a key left out = not printed. "
        "Whole-number currencies (rupiah, yen): add \"decimals\": 0. Extra lines: service, discount, rounding."
    ),
    "properties": {
        "items": {"type": "array", "minItems": 1, "items": {"type": "object",
                  "description": "name (optional), qty (default 1), price, amount (required, null if unread)"}},
        "subtotal": {"description": "text or number; null = unreadable; leave the key out = not printed"},
        "vat": {"description": "text or number; null = unreadable; leave the key out = not printed"},
        "total": {"description": "text or number; null = unreadable; leave the key out = not printed"},
        "vat_rate": {"description": "one rate in percent, text or number, default 15"},
        "prices_include_vat": {"type": "boolean", "description": "true (default): line prices include VAT"},
        "paid": {"description": "text or number; null = unreadable; leave the key out = not printed"},
        "change": {"description": "text or number; null = unreadable; leave the key out = not printed"},
        "decimals": {"type": "integer", "description": "2 (default), or 0 when the receipt has whole amounts only"},
        "service": {"description": "service charge amount; null = unreadable; key left out = not printed"},
        "discount": {"description": "amount taken off, as a positive number; null = unreadable; key left out = none"},
        "rounding": {"description": "rounding adjustment, with its sign; null = unreadable; key left out = none"},
        "vat_on_service": {"type": "boolean", "description": "is VAT charged on the service line too? default true"},
    },
    "required": ["items"],
}

# Validation accepts JSON text too (some clients send it), but the schema shown is the object.
Template = Annotated[dict[str, Any] | str, WithJsonSchema(TEMPLATE_SCHEMA)]
_SAFE_NAME = re.compile(r"[^A-Za-z0-9_-]+")

mcp = MCPServer(
    name="rtlprint",
    title="RtlPrint receipts",
    instructions=INSTRUCTIONS,
    version=__version__,
    website_url="https://github.com/ahsanishaq721/rtlprint",
    log_level="WARNING",  # the default INFO repeats every refused template on stderr, which clients show as noise
)


def _logo_dir() -> Path | bool:
    value = os.environ.get("RTLPRINT_LOGO_DIR", "").strip()
    if not value:
        return False
    root = Path(value).expanduser()
    if not root.is_dir():
        raise ToolError(f"RTLPRINT_LOGO_DIR is set to {value!r}, which is not a folder")
    return root


def output_dir() -> Path:
    value = os.environ.get("RTLPRINT_OUTPUT_DIR", "").strip()
    return Path(value).expanduser() if value else Path.home() / "rtlprint-receipts"


def _build(template: Any):
    """Template -> (receipt, image, warnings). Any problem becomes a ToolError the model can read."""
    if isinstance(template, str):  # some clients send the object as JSON text
        try:
            template = json.loads(template)
        except json.JSONDecodeError as e:
            raise ToolError(f"the template is not valid JSON (line {e.lineno}, column {e.colno}): {e.msg}") from None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            receipt = from_dict(template, allow_files=_logo_dir())
            image = receipt.image()
        except TemplateError as e:
            raise ToolError(f"{e}\nFix these and call the tool again (receipt_guide has the format).") from None
        except ValueError as e:
            raise ToolError(str(e)) from None
    notes = sorted({f"{w.category.__name__}: {w.message}" for w in caught})
    return receipt, image, notes


def _png(image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _summary(image, notes: list[str]) -> str:
    mm = image.height / 8
    text = f"Receipt {image.width} x {image.height} dots (about {mm / 10:.1f} cm of paper at 203 dpi)."
    if notes:
        text += "\nWarnings:\n" + "\n".join(f"- {n}" for n in notes)
    return text


@mcp.tool(
    title="Receipt template guide",
    annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False),
)
def receipt_guide() -> str:
    """The receipt template format: every line type, its options, limits, the Saudi riyal sign and
    ZATCA QR rules, and a full Arabic + English example. Read it before writing a template."""
    return GUIDE


@mcp.tool(
    title="Render a receipt",
    annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False),
    structured_output=False,
)
def render_receipt(
    template: Template,
) -> list:
    """Draw a receipt template as the black-and-white picture a thermal printer will print, and
    return the picture so you can check it. Nothing is saved. If the template has mistakes, all of
    them are listed with what to change."""
    _, image, notes = _build(template)
    return [Image(data=_png(image), format="png"), _summary(image, notes)]


@mcp.tool(
    title="Save a receipt (PNG + printer bytes)",
    annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False),
)
def save_receipt(
    template: Template,
    name: Annotated[str, Field(description="File name without extension, like 'order-1042'")] = "receipt",
) -> str:
    """Save a receipt as NAME.png (to look at or share) and NAME.bin (ESC/POS bytes: send them to a
    thermal printer over USB, Bluetooth or network port 9100). Files go into the RtlPrint output
    folder; an existing file is never overwritten (a number is added). Returns the two paths."""
    receipt, image, notes = _build(template)
    stem = _SAFE_NAME.sub("-", str(name)).strip("-.")[:60] or "receipt"
    folder = output_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for n in range(1, 1000):
            base = stem if n == 1 else f"{stem}-{n}"
            png_path, bin_path = folder / f"{base}.png", folder / f"{base}.bin"
            if not png_path.exists() and not bin_path.exists():
                break
        else:
            raise ToolError(f"too many receipts named {stem!r} in {folder}; choose another name")
        from .escpos import job

        with open(png_path, "xb") as f:
            f.write(_png(image))
        with open(bin_path, "xb") as f:
            f.write(job(image))
    except OSError as e:
        raise ToolError(f"cannot write to {folder}: {e.strerror or e}") from None
    return f"Saved:\n- {png_path}\n- {bin_path}\n{_summary(image, notes)}"


@mcp.tool(
    title="Check that QR codes will scan",
    annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False),
)
def check_receipt(
    template: Template,
) -> str:
    """Will the QR codes on this receipt still scan after a thermal print? Each code gets SAFE,
    TIGHT or RISKY with what to do. A simulation of print damage, not a real printer."""
    receipt, _, _ = _build(template)
    if not receipt._qrs:
        return "This receipt has no QR code, so there is nothing to check."
    try:
        return str(receipt.check())
    except ImportError as e:
        raise ToolError(f"the scan-check needs a QR reader: pip install \"rtlprint[check]\" ({e})") from None


@mcp.tool(
    title="Check the arithmetic of a receipt",
    annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False),
)
def check_totals(
    reading: Annotated[dict[str, Any] | str, WithJsonSchema(READING_SCHEMA)],
) -> str:
    """Check that the numbers read from a receipt (a photo, or the user's words) add up: qty x price
    per line, the lines against the total, the VAT split, paid minus total = change. Use it BEFORE
    drawing a receipt from a photo: a misread digit breaks a sum. Say a value could not be read with
    null; leave a key out when the receipt does not print it. Never fill an unread number yourself."""
    if isinstance(reading, str):
        try:
            reading = json.loads(reading)
        except json.JSONDecodeError as e:
            raise ToolError(f"the reading is not valid JSON (line {e.lineno}, column {e.colno}): {e.msg}") from None
    try:
        return str(totals.check_reading(reading))
    except ValueError as e:
        raise ToolError(str(e)) from None


@mcp.tool(
    title="Decode a ZATCA QR code",
    annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False),
)
def decode_zatca_qr(
    text: Annotated[str, Field(description="The Base64 text read from a Saudi e-invoice QR code")],
) -> dict[str, str]:
    """Read the Base64 text of a Saudi (ZATCA) e-invoice QR code back into its fields: seller,
    VAT number, time, total, VAT (and, in phase 2, the signature fields as hex). Useful to check a
    QR code you scanned. A helper, not a validation by ZATCA."""
    try:
        fields = zatca.decode(text)
    except zatca.ZatcaError as e:
        raise ToolError(str(e)) from None
    return {k: (v.hex() if isinstance(v, bytes) else str(v)) for k, v in fields.items()}


@mcp.resource("rtlprint://guide", name="receipt-guide", title="Receipt template guide", mime_type="text/markdown")
def guide_resource() -> str:
    """The same guide as the receipt_guide tool, for clients that read resources."""
    return GUIDE


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if args and args[0] == "--version":
        print(f"rtlprint-mcp {__version__}")
        return 0
    if args:
        print(f"rtlprint-mcp takes no arguments (got {args}); configure it with RTLPRINT_OUTPUT_DIR "
              "and RTLPRINT_LOGO_DIR", file=sys.stderr)
        return 2
    mcp.run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
