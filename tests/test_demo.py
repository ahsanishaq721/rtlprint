"""The demo in examples/from-words: a receipt from words, driven through the real MCP server.

It is a public showcase, so every claim it makes is checked here: the money adds up and matches
the owner's words, the picture is the one the template draws, the staged mistakes get the real
answers, and the whole script runs over stdio from start to finish.
"""

import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import warnings
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest
from PIL import Image, ImageChops

pytest.importorskip("mcp")

from rtlprint import LookalikeWarning, TemplateError, from_dict  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "examples" / "from-words"
BRIEF = (DEMO / "brief.md").read_text(encoding="utf-8")
TEMPLATE = json.loads((DEMO / "receipt.json").read_text(encoding="utf-8"))
CENT = Decimal("0.01")


def load_demo():
    spec = importlib.util.spec_from_file_location("from_words_demo", DEMO / "demo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pixel_difference(a: Image.Image, b: Image.Image) -> float:
    """Share of pixels that differ (FreeType and HarfBuzz builds differ slightly between machines)."""
    a, b = a.convert("L").point(lambda v: 255 if v > 127 else 0), b.convert("L").point(lambda v: 255 if v > 127 else 0)
    assert a.size == b.size
    changed = ImageChops.difference(a, b).point(lambda v: 255 if v else 0).histogram()[255]
    return changed / (a.width * a.height)


def money(text: str) -> Decimal:
    return Decimal(re.search(r"\d+(?:\.\d+)?", text).group())


# ---- the numbers ---------------------------------------------------------------------------------

def test_the_receipt_matches_the_owners_words_and_the_money_adds_up():
    kg = re.findall(r"- ([\d.]+) kg .*? at (\d+\.\d\d) per kg", BRIEF)
    coffee = re.search(r"- 1 Arabic coffee .*? at (\d+\.\d\d)", BRIEF)
    assert len(kg) == 2 and coffee
    expected = [(Decimal(q), Decimal(p)) for q, p in kg] + [(Decimal(1), Decimal(coffee.group(1)))]

    rows = [line["row"] for line in TEMPLATE["lines"] if "row" in line]
    header, items, (_, subtotal_cell), (_, vat_cell) = rows[0], rows[1:4], rows[4], rows[5]
    assert header[0].startswith("الصنف")  # the Item column
    for (qty, price), cells in zip(expected, items):
        assert money(cells[1]) == qty
        assert Decimal(cells[2]) == (qty * price).quantize(CENT)

    total = sum(Decimal(cells[2]) for cells in items)
    total_cell = next(line["total"][1] for line in TEMPLATE["lines"] if "total" in line)
    subtotal = (total / Decimal("1.15")).quantize(CENT, ROUND_HALF_UP)  # prices include 15% VAT
    assert money(total_cell) == total == Decimal("257.50")
    assert money(subtotal_cell) == subtotal and money(vat_cell) == total - subtotal
    assert subtotal + (total - subtotal) == total

    qr = next(line["zatca_qr"] for line in TEMPLATE["lines"] if "zatca_qr" in line)
    assert Decimal(qr["total"]) == total and Decimal(qr["vat"]) == total - subtotal

    vat_number = re.search(r"VAT number: (\d{15})", BRIEF).group(1)
    assert qr["vat_number"] == vat_number
    assert any(vat_number in line.get("text", "") for line in TEMPLATE["lines"])


def test_the_qr_time_is_the_shop_time_as_on_the_invoice_with_no_zone():
    """ZATCA's SDK 3.4.9 writes the QR time as IssueDate T IssueTime with no zone, and ZATCA's
    Integration Sandbox passed that (9 Dec 2026); it warned on the local time with a Z (14:20Z)."""
    shop_time = datetime(2026, 12, 9, 14, 20)
    assert "Today, 9 Dec 2026, 2:20 pm" in BRIEF
    qr = next(line["zatca_qr"] for line in TEMPLATE["lines"] if "zatca_qr" in line)
    assert qr["timestamp"] == shop_time.strftime("%Y-%m-%dT%H:%M:%S")
    assert any(shop_time.strftime("%Y-%m-%d %H:%M") in line.get("text", "") for line in TEMPLATE["lines"])


# ---- the picture ---------------------------------------------------------------------------------

def test_the_template_draws_clean_and_receipt_png_is_current():
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # no LookalikeWarning, no missing glyph
        image = from_dict(TEMPLATE).image()
    assert image.width == 576
    saved = Image.open(DEMO / "receipt.png")
    assert pixel_difference(image, saved) < 0.002  # the picture is this receipt (small font differences allowed)
    # A one-word edit moves only 0.18% of the pixels, so the picture also carries the template's
    # fingerprint. Out of date? Run: python docs/make_images.py
    fingerprint = hashlib.sha256(json.dumps(TEMPLATE, sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()
    assert saved.text.get("template-sha256") == fingerprint, "receipt.png is out of date: run python docs/make_images.py"


def test_the_files_write_the_riyal_sign_as_an_escape():
    """An editor or tool can turn the escape into the real sign (it happened). Keep the text plain."""
    for path in (*DEMO.glob("*.json"), *DEMO.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert chr(0x20C1) not in text and chr(0x20C0) not in text, path.name


# ---- the staged drafts get the real answers ------------------------------------------------------

def test_each_staged_draft_gets_the_servers_real_answer():
    one, two, three = (d for _, d in load_demo().drafts(TEMPLATE))

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", LookalikeWarning)  # draft 1 has the wrong sign too; the errors come first
        with pytest.raises(TemplateError) as e:
            from_dict(one, allow_files=False)
    problems = "\n".join(e.value.errors)
    assert len(e.value.errors) == 5
    for part in ("unknown options for title: 'align'", "use 'center'", "widths needs a list of 3",
                 "is not 15 digits", "files are not allowed"):
        assert part in problems

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", LookalikeWarning)  # the wrong sign comes first, the time error second
        with pytest.raises(ValueError, match="timestamp '2026-12-09 14:20' is not ISO 8601"):
            from_dict(two, allow_files=False)

    with pytest.warns(LookalikeWarning, match="U\\+20C0"):
        from_dict(three, allow_files=False).image()

    fixed = copy.deepcopy(three)  # one change away from the final receipt: the sign
    fixed["lines"][14]["total"][1] = TEMPLATE["lines"][14]["total"][1]
    assert fixed == TEMPLATE


# ---- the whole script, over stdio ----------------------------------------------------------------

def test_the_demo_runs_from_start_to_end_over_stdio(tmp_path):
    proc = subprocess.run([sys.executable, str(DEMO / "demo.py"), "--out", str(tmp_path)],
                          capture_output=True, timeout=300, cwd=tmp_path)
    out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 0, out[-1500:] + err[-1500:]
    for part in ("5 problems in the template", "timestamp '2026-12-09 14:20' is not ISO 8601",
                 "LookalikeWarning", "QR 1: SAFE", "1 image", "Not tested on a real printer"):
        assert part in out, part
    assert "failed" not in err  # the server stays quiet about templates it refuses

    png, data = tmp_path / "tamr-al-madina.png", tmp_path / "tamr-al-madina.bin"
    assert png.is_file() and data.is_file()
    assert pixel_difference(Image.open(png), Image.open(DEMO / "receipt.png")) < 0.002
    assert b"\x1d\x76\x30" in data.read_bytes()  # GS v 0: the raster command


# ---- the README ----------------------------------------------------------------------------------

def test_readme_quotes_the_brief_word_for_word_and_shows_the_picture():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    quote = "\n".join(f"> {line}" if line else ">" for line in BRIEF.strip().splitlines())
    assert quote in readme
    assert "docs/images/demo-from-words.png" in readme
    assert "examples/from-words/demo.py" in readme
