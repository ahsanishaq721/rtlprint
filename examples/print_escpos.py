"""Send a sample receipt to a network printer or try it in memory with Dummy."""

import argparse
from contextlib import closing

from rtlprint import Receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", help="Printer IP or hostname on port 9100. Omit to use Dummy.")
    args = parser.parse_args()

    try:
        from escpos.printer import Dummy, Network
    except ModuleNotFoundError as exc:
        if exc.name != "escpos":
            raise
        parser.error("This example needs python-escpos. Run python -m pip install python-escpos")

    receipt = Receipt(paper="80mm")
    receipt.title("مقهى النخلة")
    receipt.row("قهوة / Coffee", "30.00")
    receipt.total("الإجمالي / Total", "30.00")

    data = receipt.escpos()
    with closing(Network(args.host) if args.host else Dummy()) as printer:
        printer._raw(data)
        if not args.host:
            print(f"Sent {len(data)} bytes to Dummy. No printer was contacted.")


if __name__ == "__main__":
    main()
