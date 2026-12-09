"""A receipt from words, with the RtlPrint MCP server. Runs offline, no AI model and no account.

    pip install "rtlprint[mcp]"
    python examples/from-words/demo.py

What you see is what an AI assistant sees when it makes a receipt for a shop owner (brief.md):
it sends a template to the real `rtlprint-mcp` server (over stdio, the way Claude, Codex, Cursor
and the others start it), reads the answer, fixes what the server lists, and ends with a receipt
it has looked at, scan-checked and saved.

The first three drafts below are STAGED: they hold mistakes that are easy to make, written by
hand for this demo. The final template, receipt.json, is the one Claude Code wrote from
brief.md. Every error and warning you see is the server's real answer.

All shop details, the VAT number and the prices are made up.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def drafts(final: dict) -> list[tuple[str, dict]]:
    """Three early drafts of the final receipt, each with the mistakes a model really makes."""
    one = copy.deepcopy(final)
    lines = one["lines"]
    lines[0]["align"] = "center"                       # a title is always centred: no such option
    lines[1]["align"] = "middle"                       # the word is 'center'
    lines[7]["widths"] = [3, 1.3]                      # 3 cells, 2 widths
    lines[14]["total"][1] = "257.50 \u20c0"            # a lookalike of the riyal sign (U+20C0 is the som sign)
    lines[15]["zatca_qr"]["vat_number"] = "39999999990003"            # one digit short
    lines[15]["zatca_qr"]["timestamp"] = "2026-12-09 14:20"           # local time, not ISO 8601
    lines.append({"logo": "tamr.png", "width": "50"})  # a file, and a width with no unit

    two = copy.deepcopy(one)                            # the problems listed above are fixed...
    del two["lines"][0]["align"]
    two["lines"][1]["align"] = "center"
    two["lines"][7]["widths"] = final["lines"][7]["widths"]
    two["lines"][15]["zatca_qr"]["vat_number"] = "399999999900003"
    del two["lines"][-1]                                # ...but the time is still wrong

    three = copy.deepcopy(two)
    three["lines"][15]["zatca_qr"]["timestamp"] = "2026-12-09T14:20:00"    # as on the invoice, no zone (as ZATCA's SDK writes it)
    return [
        ("Draft 1: the first try", one),
        ("Draft 2: fixed what was listed", two),
        ("Draft 3: the time is fixed", three),
    ]


def say(text: str = "") -> None:
    print(text, flush=True)


def reply_text(result) -> str:
    return "\n".join(c.text for c in result.content if c.type == "text").strip()


def show(result, limit: int = 1400) -> None:
    text = reply_text(result)
    for line in (text[:limit] + (" ..." if len(text) > limit else "")).splitlines():
        say(f"    {line}")


async def run(out: Path) -> int:
    from mcp import Client, StdioServerParameters

    final = json.loads((HERE / "receipt.json").read_text(encoding="utf-8"))
    env = {**os.environ, "RTLPRINT_OUTPUT_DIR": str(out)}
    server = StdioServerParameters(command=sys.executable, args=["-m", "rtlprint.mcp_server"], env=env)

    say("The shop owner says (brief.md):")
    for line in (HERE / "brief.md").read_text(encoding="utf-8").strip().splitlines():
        say(f"  | {line}")
    say()
    say("Staged drafts: mistakes that are easy to make. The answers below are the server's real ones.")

    async with Client(server) as client:
        tools = sorted(t.name for t in (await client.list_tools()).tools)
        say(f"The assistant starts rtlprint-mcp (stdio). Tools: {', '.join(tools)}")

        for title, draft in drafts(final):
            say()
            say(f"== {title} -> render_receipt")
            result = await client.call_tool("render_receipt", {"template": draft})
            say("  " + ("The server refuses it:" if result.is_error else "The server draws it, with a warning:"))
            show(result)
            if not result.is_error and "LookalikeWarning" not in reply_text(result):
                say("  (expected a LookalikeWarning here)")
                return 1

        say()
        say("== Final: receipt.json (written by Claude Code from brief.md) -> render_receipt")
        result = await client.call_tool("render_receipt", {"template": final})
        if result.is_error or "Warnings" in reply_text(result):
            show(result)
            return 1
        show(result)
        say("  The picture comes back too, so the assistant can look at it: "
            f"{sum(c.type == 'image' for c in result.content)} image.")

        say()
        say("== check_receipt: will the QR scan after a cheap thermal print?")
        result = await client.call_tool("check_receipt", {"template": final})
        show(result)
        if result.is_error:
            return 1

        say()
        say("== save_receipt")
        result = await client.call_tool("save_receipt", {"template": final, "name": "tamr-al-madina"})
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
    ap = argparse.ArgumentParser(description="A receipt from words, with the RtlPrint MCP server (offline).")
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
