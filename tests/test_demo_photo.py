"""The demo in examples/from-photo: a receipt from a photo of an old paper receipt.

A public showcase, so every claim is checked here: the made-up receipt is itself correct, what Claude
Code read from the photo matches what the photo really shows (and nothing hidden was guessed), the new
receipt carries exactly what was read plus what the owner answered, and the whole script runs over stdio.
"""

import copy
import hashlib
import importlib.util
import io
import json
import re
import subprocess
import sys
import warnings
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageStat

pytest.importorskip("mcp")

from rtlprint import check_reading, from_dict  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "examples" / "from-photo"
TRUTH = json.loads((DEMO / "truth.json").read_text(encoding="utf-8"))
READING = json.loads((DEMO / "reading.json").read_text(encoding="utf-8"))
TEMPLATE = json.loads((DEMO / "receipt.json").read_text(encoding="utf-8"))
BRIEF = (DEMO / "brief.md").read_text(encoding="utf-8")
REPLY = (DEMO / "owner-reply.md").read_text(encoding="utf-8")
PRINTED = READING["printed"]


def load(name):
    spec = importlib.util.spec_from_file_location(f"from_photo_{name}", DEMO / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pixel_difference(a: Image.Image, b: Image.Image) -> float:
    a, b = a.convert("L").point(lambda v: 255 if v > 127 else 0), b.convert("L").point(lambda v: 255 if v > 127 else 0)
    assert a.size == b.size
    changed = ImageChops.difference(a, b).point(lambda v: 255 if v else 0).histogram()[255]
    return changed / (a.width * a.height)


# ---- the made-up receipt in the photo ------------------------------------------------------------

def test_the_made_up_receipt_adds_up_by_itself():
    amounts = {
        "items": [{"qty": i["qty"], "price": i["price"], "amount": i["amount"]} for i in TRUTH["items"]],
        **{k: TRUTH[k] for k in ("subtotal", "vat", "total", "vat_rate", "paid", "change")},
    }
    report = check_reading(amounts)
    assert report.complete, str(report)
    assert len(TRUTH["vat_number"]) == 15 and TRUTH["vat_number"].isdigit()


def test_the_old_receipt_draws_clean_and_prints_each_field_of_the_truth():
    mod = load("make_photo")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        image = from_dict(mod.old_receipt(TRUTH)).image()
    assert image.width == 384  # 58 mm
    template = mod.old_receipt(TRUTH)
    printed = json.dumps(template, ensure_ascii=False)
    for item in TRUTH["items"]:
        for key in ("name_ar", "name_en", "amount"):
            assert item[key] in printed
    for key in ("receipt_no", "date", "time", "vat_number", "total", "paid", "change"):
        assert TRUTH[key] in printed


def test_photo_jpg_is_the_one_the_script_draws():
    mod = load("make_photo")
    saved = Image.open(DEMO / "photo.jpg")
    assert saved.size == (1200, 1700) and saved.format == "JPEG"
    comment = saved.info.get("comment", b"")
    assert f"source-sha256={mod.fingerprint()}".encode() in comment, "photo.jpg is out of date: run python examples/from-photo/make_photo.py"
    buffer = io.BytesIO()
    mod.make_photo(TRUTH).save(buffer, "JPEG", quality=72, optimize=True)  # the script is seeded: the same picture again
    again = Image.open(io.BytesIO(buffer.getvalue()))
    mean = sum(ImageStat.Stat(ImageChops.difference(again.convert("L"), saved.convert("L"))).mean)
    assert mean < 1.0, f"the script no longer draws this photo (mean grey difference {mean:.2f})"


# ---- what was read from the photo ----------------------------------------------------------------

def test_every_value_read_matches_the_photo_and_every_hidden_one_is_listed():
    for key in ("shop_ar", "shop_en", "branch", "receipt_no", "date", "time", "cashier"):
        assert PRINTED[key] == TRUTH[key], key
    items = READING["amounts"]["items"]
    assert len(items) == len(TRUTH["items"])
    for read, real in zip(items, TRUTH["items"]):
        assert read["name"] == f"{real['name_ar']} / {real['name_en']}"
        assert read["qty"] == real["qty"] and read["price"] == real["price"]
    for key in ("subtotal", "vat_rate", "vat", "total", "paid", "change"):
        assert READING["amounts"][key] == TRUTH[key], key

    # a value is null exactly where the photo hides it, and the reading says so
    hidden_by_photo = set(TRUTH["hidden"])
    assert hidden_by_photo == {"vat_number", "items[2].amount"}
    listed = {u["field"] for u in READING["unreadable"]}
    assert listed == hidden_by_photo
    assert PRINTED["vat_number"] is None and items[2]["amount"] is None
    assert [i["amount"] for i in items if i["amount"] is not None] == [
        r["amount"] for k, r in enumerate(TRUTH["items"]) if f"items[{k}].amount" not in hidden_by_photo]


def test_the_partly_readable_vat_number_is_true_and_nothing_hidden_was_guessed():
    seen, real = PRINTED["vat_number_seen"], TRUTH["vat_number"]
    assert real.startswith(seen["first_digits"]) and real.endswith(seen["last_digits"])
    assert len(real) - len(seen["first_digits"]) - len(seen["last_digits"]) == seen["digits_hidden"]
    middle = real[len(seen["first_digits"]):len(real) - len(seen["last_digits"])]
    raw = (DEMO / "reading.json").read_text(encoding="utf-8")
    assert real not in raw and middle not in raw       # the hidden digits appear nowhere in the reading
    assert raw.count('"41.00"') == 1                   # the faded amount: only the unit price beside it was read


def test_the_reading_adds_up_except_for_what_is_hidden():
    report = check_reading(READING["amounts"])
    assert report.ok and not report.complete
    assert {f.where.split(" (")[0] for f in report.findings if f.status == "missing"} == {"item 3"}
    assert "both ways agree" in str(report)


# ---- the staged mistakes and the owner's answers -------------------------------------------------

def test_the_staged_first_reading_has_two_mistakes_and_check_totals_catches_both():
    first = load("demo").staged_reading(READING)
    real = READING["amounts"]
    differences = [(i, k) for i, (a, b) in enumerate(zip(first["items"], real["items"])) for k in a if a[k] != b[k]]
    assert differences == [(2, "amount"), (4, "qty")]          # a faded amount guessed, a 6 read as an 8
    report = check_reading(first)
    wrong = {f.where.split(" (")[0] for f in report.findings if f.status == "mismatch"}
    assert wrong == {"item 3", "item 5", "lines"} and not report.ok


def test_the_owners_answers_fit_what_was_readable_and_complete_the_reading():
    demo = load("demo")
    answers = demo.owner_answers(REPLY)
    assert answers == {"vat_number": TRUTH["vat_number"], "rice_amount": TRUTH["items"][2]["amount"], "receipt_no": "000418"}
    assert demo.fits_what_was_seen(answers["vat_number"], PRINTED["vat_number_seen"])
    for wrong in ("39999999990003", "3999999999000039", "299999999900003", "399999999900002", "39999990000003"):
        assert not demo.fits_what_was_seen(wrong, PRINTED["vat_number_seen"]), wrong   # wrong length, start or end
    # The limit of the check: a wrong digit INSIDE the hidden part fits too. Only the owner knows those digits.
    assert demo.fits_what_was_seen("399999999999003", PRINTED["vat_number_seen"])
    confirmed = copy.deepcopy(READING["amounts"])
    confirmed["items"][2]["amount"] = answers["rice_amount"]
    assert check_reading(confirmed).complete


# ---- the new receipt -----------------------------------------------------------------------------

def rows(template):
    return [line["row"] for line in template["lines"] if "row" in line]


def test_the_new_receipt_carries_what_was_read_and_what_the_owner_answered():
    answers = load("demo").owner_answers(REPLY)
    items = copy.deepcopy(READING["amounts"]["items"])
    items[2]["amount"] = answers["rice_amount"]
    lines = TEMPLATE["lines"]
    texts = [line.get("text", "") for line in lines]
    item_rows = [r for r in rows(TEMPLATE) if len(r) == 3][1:]       # after the column header
    for item, row in zip(items, item_rows):
        assert item["name"] in texts
        assert row == [item["qty"], item["price"], item["amount"]]
    assert len(item_rows) == len(items)

    amounts = READING["amounts"]
    cells = {r[0].split(" / ")[-1].split()[0]: r[1] for r in rows(TEMPLATE) if len(r) == 2}
    sign = chr(0x20C1)
    assert cells["Subtotal"] == f"{amounts['subtotal']} {sign}" and cells["VAT"] == f"{amounts['vat']} {sign}"
    assert next(l["total"][1] for l in lines if "total" in l) == f"{amounts['total']} {sign}"
    assert cells["Cash"] == f"{amounts['paid']} {sign}" and cells["Change"] == f"{amounts['change']} {sign}"

    qr = next(l["zatca_qr"] for l in lines if "zatca_qr" in l)
    assert qr["vat_number"] == answers["vat_number"] and qr["total"] == amounts["total"] and qr["vat"] == amounts["vat"]
    assert qr["seller"] == PRINTED["shop_ar"]
    assert any(answers["vat_number"] in t for t in texts) and any(f"Invoice No: {answers['receipt_no']}" in t for t in texts)


def test_the_new_receipt_uses_todays_time_from_the_brief_not_the_old_receipts_date():
    assert "9 Dec 2026, 7:05 pm" in BRIEF and "58 mm" in BRIEF
    qr = next(l["zatca_qr"] for l in TEMPLATE["lines"] if "zatca_qr" in l)
    assert qr["timestamp"] == "2026-12-09T19:05:00"                    # no zone, as on the invoice
    assert any("Date: 2026-12-09 19:05" in l.get("text", "") for l in TEMPLATE["lines"])
    raw = (DEMO / "receipt.json").read_text(encoding="utf-8")
    assert TRUTH["date"] not in raw and TRUTH["receipt_no"] not in raw  # nothing of the old sale's date or number
    assert TEMPLATE["paper"] == "58mm"


def test_the_template_draws_clean_and_receipt_png_is_current():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        image = from_dict(TEMPLATE).image()
    assert image.width == 384
    saved = Image.open(DEMO / "receipt.png")
    assert pixel_difference(image, saved) < 0.002
    fingerprint = hashlib.sha256(json.dumps(TEMPLATE, sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()
    assert saved.text.get("template-sha256") == fingerprint, "receipt.png is out of date: run python docs/make_images.py"
    assert from_dict(TEMPLATE).check().ok


def test_the_files_write_the_riyal_sign_as_an_escape():
    for path in (*DEMO.glob("*.json"), *DEMO.glob("*.py"), *DEMO.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        assert chr(0x20C1) not in text and chr(0x20C0) not in text, path.name


def test_the_old_receipts_x_cell_problem_is_real():
    """Why the template uses separate cells for quantity and price: '2 x 6.50' in one cell of a
    right-to-left line prints as 'x 6.50 2' (the Latin x starts a left-to-right run)."""
    from rtlprint.bidi import visual_runs

    assert [r.text for r in visual_runs("2 x 6.50", True)] == ["x 6.50", " ", "2"]


# ---- the whole script, over stdio ----------------------------------------------------------------

def test_the_demo_runs_from_start_to_end_over_stdio(tmp_path):
    proc = subprocess.run([sys.executable, str(DEMO / "demo.py"), "--out", str(tmp_path)],
                          capture_output=True, timeout=300, cwd=tmp_path)
    out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 0, out[-1500:] + err[-1500:]
    for part in ("Not read: vat_number; items[2].amount", "7 fine, 3 wrong", "8 fine, 0 wrong, 2 to confirm",
                 "both ways agree", "fits what was readable", "10 fine, 0 wrong, 0 to confirm",
                 "QR 1: SAFE", "1 image", "Not tested on a real printer"):
        assert part in out, part
    assert "failed" not in err
    png, data = tmp_path / "al-waha.png", tmp_path / "al-waha.bin"
    assert png.is_file() and data.is_file()
    assert pixel_difference(Image.open(png), Image.open(DEMO / "receipt.png")) < 0.002
    assert b"\x1d\x76\x30" in data.read_bytes()


# ---- the README ----------------------------------------------------------------------------------

def test_readme_quotes_the_brief_and_the_owners_answers_word_for_word():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for source in (BRIEF, REPLY):
        quote = "\n".join(f"> {line}" if line else ">" for line in source.strip().splitlines())
        assert quote in readme
    assert "docs/images/demo-from-photo.png" in readme and "examples/from-photo/demo.py" in readme
    assert re.search(r"photo\.jpg", readme)


def test_the_before_and_after_picture_is_drawn_from_the_real_check_and_the_readme_shows_it():
    """docs/images/check-totals.png: its numbers come from check_totals, and its own asserts fail if the
    staged mistakes stop being caught (3 wrong) or the answered reading stops being complete."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("make_images", ROOT / "docs" / "make_images.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    img = module.check_totals_picture()
    assert img.width == 1500 and 700 < img.height < 1000
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/images/check-totals.png" in readme
    assert "[see how](#try-it-a-receipt-from-a-photo)" in readme
