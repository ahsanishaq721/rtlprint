"""rtlprint render receipt.json -o receipt.png [--escpos receipt.bin]
rtlprint check receipt.json        (will the QR codes scan after a thermal print?)
rtlprint totals reading.json      (does the arithmetic of a receipt add up? for copying from a photo)
rtlprint zatca-qr --seller ... --vat-number ... --time ... --total ... --vat ...
rtlprint zatca-decode <Base64 text from a ZATCA QR code>
rtlprint guide                     (the JSON template format, for people and AI assistants)
rtlprint mcp                       (the MCP server for AI assistants, same as rtlprint-mcp; needs rtlprint[mcp])
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__, zatca
from .template import TemplateError, load


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rtlprint", description="Arabic + English receipts for thermal printers (Urdu and Persian work too)")
    p.add_argument("--version", action="version", version=f"rtlprint {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("render", help="render a JSON receipt template")
    r.add_argument("template", help="path to a JSON receipt template")
    r.add_argument("-o", "--output", help="PNG file to write")
    r.add_argument("--escpos", help="file to write ESC/POS printer bytes to")
    r.add_argument("--no-cut", action="store_true", help="do not add a paper cut to the ESC/POS bytes")
    c = sub.add_parser("check", help="will the QR codes on this receipt still scan after a thermal print? (needs rtlprint[check])")
    c.add_argument("template", help="path to a JSON receipt template")
    t = sub.add_parser("totals", help="check that the numbers read from a receipt add up (a JSON file with items, total, vat ...)")
    t.add_argument("reading", help="path to a JSON file with items, total, vat ... (a key left out = not printed, null = unreadable)")
    z = sub.add_parser("zatca-qr", help="print the Base64 text of a ZATCA e-invoice QR code (a helper, not a certification)")
    z.add_argument("--seller", required=True)
    z.add_argument("--vat-number", required=True)
    z.add_argument("--time", required=True, help="the invoice's date and time with no zone, like 2026-12-05T13:30:00")
    z.add_argument("--total", required=True, help="invoice total with VAT, like 48.50")
    z.add_argument("--vat", required=True, help="VAT amount, like 6.33")
    z.add_argument("--no-vat-check", action="store_true", help="do not require the VAT number to have 15 digits")
    d = sub.add_parser("zatca-decode", help="read a ZATCA QR text back into its fields (as JSON)")
    d.add_argument("payload", help="the Base64 text")
    sub.add_parser("guide", help="print the JSON template format, rules and an example (Markdown)")
    sub.add_parser("mcp", help="run the MCP server for AI assistants over stdio (needs rtlprint[mcp])")
    args = p.parse_args(argv)

    if args.command == "mcp":
        from . import mcp_server  # the extra is imported only when asked for

        return mcp_server.main([])
    if args.command == "guide":
        from importlib.resources import files

        text = files("rtlprint").joinpath("guide.md").read_text(encoding="utf-8")
        sys.stdout.buffer.write(text.encode("utf-8"))  # UTF-8 on every console, Arabic included
        return 0
    if args.command == "check":
        try:
            report = load(args.template).check()
        except TemplateError as e:
            print(f"rtlprint: {e}", file=sys.stderr)
            return 2
        except ImportError as e:
            print(f"rtlprint: {e}", file=sys.stderr)
            return 2
        print(report)
        return 0 if report.ok else 1
    if args.command == "totals":
        from .totals import check_reading

        try:
            with open(args.reading, encoding="utf-8") as f:
                report = check_reading(json.load(f))
        except (OSError, ValueError) as e:  # a bad file, bad JSON or a bad value: one clear line
            print(f"rtlprint: {e}", file=sys.stderr)
            return 2
        sys.stdout.buffer.write((str(report) + chr(10)).encode("utf-8"))  # UTF-8 on every console
        return 0 if report.ok else 1
    if args.command == "zatca-qr":
        try:
            print(zatca.encode(args.seller, args.vat_number, args.time, args.total, args.vat, strict=not args.no_vat_check))
        except zatca.ZatcaError as e:
            print(f"rtlprint: {e}", file=sys.stderr)
            return 2
        return 0
    if args.command == "zatca-decode":
        try:
            fields = zatca.decode(args.payload)
        except zatca.ZatcaError as e:
            print(f"rtlprint: {e}", file=sys.stderr)
            return 2
        # bytes fields (tags 6 to 9) are shown as hex; ASCII escapes keep Arabic safe on any console
        show = {k: (v.hex() if isinstance(v, bytes) else v) for k, v in fields.items()}
        print(json.dumps(show, indent=2, ensure_ascii=True))
        return 0

    if not args.output and not args.escpos:
        p.error("give -o/--output, --escpos or both")
    try:
        receipt = load(args.template)
        image = receipt.image()
    except TemplateError as e:
        print(f"rtlprint: {e}", file=sys.stderr)
        return 2
    try:
        if args.output:
            image.save(args.output, format="PNG")
        if args.escpos:
            from .escpos import job

            with open(args.escpos, "wb") as f:
                f.write(job(image, cut=not args.no_cut))
    except OSError as e:
        print(f"rtlprint: cannot write output: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
