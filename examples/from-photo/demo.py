"""A receipt from a photo, with the RtlPrint MCP server. Runs offline, no AI model and no account.

    pip install "rtlprint[mcp]"
    python examples/from-photo/demo.py

The story (brief.md): a shop owner sends a photo of an old paper receipt (photo.jpg) and asks for the
same receipt, as a Saudi simplified tax invoice, for a new printer. Reading the photo is the one step a
script cannot replay: reading.json is what Claude Code wrote after looking at photo.jpg. Everything
after it runs here against the real `rtlprint-mcp` server over stdio, the way Claude, Codex, Cursor and
the others start it:

  1. a STAGED first reading with two mistakes that are easy to make from a photo (a 6 read as an 8, and
     a faded amount filled in by a guess) -> check_totals catches both
  2. the real reading -> check_totals: everything adds up; two values are listed as not read
  3. the owner's answers (owner-reply.md, also staged) -> checked against what was readable
  4. the receipt (receipt.json) -> render_receipt, check_receipt, save_receipt

The staged reading and the owner's answers are written by hand for this demo and say so. All shop
details, the VAT number and the prices are made up.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def staged_reading(reading: dict) -> dict:
    """A first reading with the two mistakes a model really makes from a photo."""
    first = copy.deepcopy(reading["amounts"])
    first["items"][4]["qty"] = "8"           # a 6 read as an 8
    first["items"][2]["amount"] = "47.00"    # the faded amount "read" anyway: a guess, not a reading
    return first


def owner_answers(text: str) -> dict:
    """The three facts in owner-reply.md."""
    vat = re.search(r"VAT number is (\d+)", text).group(1)
    rice = re.search(r"rice is (\d+\.\d\d)", text).group(1)
    number = re.search(r"receipt number is (\d+)", text).group(1)
    return {"vat_number": vat, "rice_amount": rice, "receipt_no": number}


def fits_what_was_seen(vat_number: str, seen: dict) -> bool:
    """An answer about something that was partly readable must agree with the part that was readable."""
    hidden = seen["digits_hidden"]
    return (len(vat_number) == len(seen["first_digits"]) + hidden + len(seen["last_digits"])
            and vat_number.startswith(seen["first_digits"]) and vat_number.endswith(seen["last_digits"]))


def say(text: str = "") -> None:
    print(text, flush=True)


def reply_text(result) -> str:
    return "\n".join(c.text for c in result.content if c.type == "text").strip()


def show(result, limit: int = 2200) -> None:
    text = reply_text(result)
    for line in (text[:limit] + (" ..." if len(text) > limit else "")).splitlines():
        say(f"    {line}")


async def run(out: Path) -> int:
    from mcp import Client, StdioServerParameters

    reading = json.loads((HERE / "reading.json").read_text(encoding="utf-8"))
    final = json.loads((HERE / "receipt.json").read_text(encoding="utf-8"))
    env = {**os.environ, "RTLPRINT_OUTPUT_DIR": str(out)}
    server = StdioServerParameters(command=sys.executable, args=["-m", "rtlprint.mcp_server"], env=env)

    say("The shop owner says (brief.md), and sends photo.jpg:")
    for line in (HERE / "brief.md").read_text(encoding="utf-8").strip().splitlines():
        say(f"  | {line}")
    say()
    say("Claude Code looked at the photo and wrote reading.json (not replayed here: that step needs a model).")
    say("Not read: " + "; ".join(u["field"] for u in reading["unreadable"]))

    async with Client(server) as client:
        tools = sorted(t.name for t in (await client.list_tools()).tools)
        say(f"The assistant starts rtlprint-mcp (stdio). Tools: {', '.join(tools)}")

        say()
        say("== STAGED first reading (two mistakes) -> check_totals")
        result = await client.call_tool("check_totals", {"reading": staged_reading(reading)})
        show(result)
        if result.is_error or reply_text(result).count("MISMATCH") < 3:
            say("  (expected the two mistakes to be caught)")
            return 1

        say()
        say("== The real reading (reading.json) -> check_totals")
        result = await client.call_tool("check_totals", {"reading": reading["amounts"]})
        show(result)
        text = reply_text(result)
        if result.is_error or "MISMATCH" in text or "2 to confirm" not in text:
            return 1

        say()
        say("== The owner answers (owner-reply.md, staged)")
        for line in (HERE / "owner-reply.md").read_text(encoding="utf-8").strip().splitlines():
            say(f"  | {line}")
        answers = owner_answers((HERE / "owner-reply.md").read_text(encoding="utf-8"))
        seen = reading["printed"]["vat_number_seen"]
        say(f"  The VAT number fits what was readable ({seen['first_digits']}..., ...{seen['last_digits']}, "
            f"{seen['digits_hidden']} digits hidden, 15 in all): {fits_what_was_seen(answers['vat_number'], seen)}")
        if not fits_what_was_seen(answers["vat_number"], seen):
            return 1
        confirmed = copy.deepcopy(reading["amounts"])
        confirmed["items"][2]["amount"] = answers["rice_amount"]
        say("  check_totals again, with the rice amount the owner confirmed:")
        result = await client.call_tool("check_totals", {"reading": confirmed})
        show(result)
        if result.is_error or "0 wrong, 0 to confirm" not in reply_text(result):
            return 1

        say()
        say("== receipt.json -> render_receipt")
        result = await client.call_tool("render_receipt", {"template": final})
        if result.is_error or "Warnings" in reply_text(result):
            show(result)
            return 1
        show(result)
        say("  The picture comes back too, so the assistant can look at it: "
            f"{sum(c.type == 'image' for c in result.content)} image.")

        say()
        say("== check_receipt: will the QR code scan after a cheap thermal print?")
        result = await client.call_tool("check_receipt", {"template": final})
        show(result)
        if result.is_error:
            return 1

        say()
        say("== save_receipt")
        result = await client.call_tool("save_receipt", {"template": final, "name": "al-waha"})
        show(result)
        if result.is_error:
            return 1

    say()
    say("Printing is your step: send the .bin file to the printer (USB, Bluetooth or network port 9100).")
    say("Not tested on a real printer yet: this shows the bytes and the picture, not a printed receipt.")
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Arabic in the answers, on a Windows console too
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="A receipt from a photo, with the RtlPrint MCP server (offline).")
    ap.add_argument("--out", type=Path, help="where save_receipt writes the files (default: a new temporary folder)")
    args = ap.parse_args(argv)
    try:
        import mcp  # noqa: F401
    except ImportError:
        print('This demo needs the MCP extra: pip install "rtlprint[mcp]"', file=sys.stderr)
        return 2
    out = args.out or Path(tempfile.mkdtemp(prefix="rtlprint-demo-"))
    return asyncio.run(run(out))


if __name__ == "__main__":
    raise SystemExit(main())
