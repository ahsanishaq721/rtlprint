"""rtlprint render receipt.json -o receipt.png [--escpos receipt.bin]"""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .template import TemplateError, load


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rtlprint", description="Urdu/Arabic/English receipts for thermal printers")
    p.add_argument("--version", action="version", version=f"rtlprint {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("render", help="render a JSON receipt template")
    r.add_argument("template", help="path to a JSON receipt template")
    r.add_argument("-o", "--output", help="PNG file to write")
    r.add_argument("--escpos", help="file to write ESC/POS printer bytes to")
    r.add_argument("--no-cut", action="store_true", help="do not add a paper cut to the ESC/POS bytes")
    args = p.parse_args(argv)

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
