"""check_totals on real receipt photos (tests/real_photos).

Claude Code read 25 real receipt photos (CORD-v2 phone photos, SROIE scans, six of them made worse on purpose:
blurred, small, faded, noisy, tilted, strong JPEG). The reading of each one was written down BEFORE it was
compared with the dataset's own ground truth. The readings are kept here as plain JSON, so these tests run
offline, with no photos in the repository.

What is proved here: the readings equal the dataset's numbers; check_totals gives the same verdict on every
case as when it was first run; a wrong digit in any number that can be cross-checked is caught; a value that
could not be read is `null`, and the number the tool works out for it equals the truth.
What is NOT proved here: that a model reads a *new* photo right (this needs the photo); see README.md there.
"""

import copy
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest

from rtlprint import check_reading

HERE = Path(__file__).resolve().parent / "real_photos"
CASES = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "cases").glob("*.json"))}
IDS = list(CASES)

TOP = ("subtotal", "vat", "total", "paid", "change", "service", "discount", "rounding")


def digits(v):
    return re.sub(r"[^0-9]", "", str(v))


def number(text, decimals):
    """A truth string such as '43.636' or '1,234.50' as a Decimal (a dot is a thousands mark when decimals is 0)."""
    t = str(text).replace(",", "")
    return Decimal(digits(t)) if decimals == 0 else Decimal(t)


def test_there_are_cases_from_both_datasets_and_blurred_ones():
    assert len(CASES) >= 25
    assert sum(c["id"].startswith("cord-") for c in CASES.values()) >= 15
    assert sum(c["id"].startswith("sroie-") for c in CASES.values()) >= 8
    assert sum("blurred" in i for i in IDS) == 6
    assert all(c["id"] == i for i, c in CASES.items())


@pytest.mark.parametrize("cid", IDS)
def test_the_reading_equals_the_datasets_own_numbers(cid):
    case = CASES[cid]
    reading, truth = case["reading"], case["truth"]
    for key in TOP:
        if reading.get(key) is not None and key in truth:
            assert digits(reading[key]) == digits(truth[key]), f"{cid} {key}"
    if "item_amounts" in truth:
        read = sorted(digits(i["amount"]) for i in reading["items"]
                      if i.get("amount") not in (None, "0", "0.00") and not str(i["amount"]).startswith("-"))
        assert read == sorted(digits(a) for a in truth["item_amounts"]), cid
    # every case has at least the total to compare with, except where the photo hid it
    assert "total" in truth, cid
    if reading.get("total") is not None:
        assert digits(reading["total"]) == digits(truth["total"])


@pytest.mark.parametrize("cid", [i for i in IDS if i.startswith("sroie-")])
def test_every_number_read_from_a_scan_is_a_printed_word_in_the_datasets_text(cid):
    proof = CASES[cid]["printed_text_check"]
    assert proof["found_in_dataset_text"], cid
    assert proof["not_found"] == [], cid


@pytest.mark.parametrize("cid", IDS)
def test_check_totals_gives_the_recorded_verdict(cid):
    case = CASES[cid]
    r = check_reading(case["reading"])
    exp = case["expect"]
    assert r.ok is exp["ok"]
    assert r.complete is exp["complete"]
    assert {s: r.count(s) for s in ("ok", "note", "mismatch", "missing")} == exp["counts"], str(r)
    assert [(f.where, f.text) for f in r.findings if f.status == "missing" and re.search(r"would be", f.text)] \
        == [(c["where"], c["text"]) for c in exp["candidates"]]


def test_a_receipt_that_was_not_read_wrong_is_never_called_wrong():
    """Only one case ends with a MISMATCH, and it is explained: no reading is wrong in a digit."""
    bad = [i for i, c in CASES.items() if c["expect"]["counts"]["mismatch"]]
    assert bad == ["cord-033"], bad  # the receipt's own rule; see its "why"
    assert "why" in CASES["cord-033"]


@pytest.mark.parametrize("cid", [i for i in IDS if any(c["where"] in ("VAT", "paid", "rounding", "lines")
                                                        for c in CASES[i]["expect"]["candidates"])])
def test_what_the_tool_works_out_for_an_unreadable_number_equals_the_truth(cid):
    case = CASES[cid]
    reading, truth = case["reading"], case["truth"]
    where_to_key = {"VAT": "vat", "paid": "paid", "rounding": "rounding", "lines": "total"}
    checked = 0
    for cand in case["expect"]["candidates"]:
        key = where_to_key.get(cand["where"])
        if key is None or key not in truth:
            continue
        if cand["where"] == "lines":
            m = re.search(r"add up to (-?[\d.]+), so it would be that", cand["text"])
        else:
            m = re.search(r"would be (-?[\d.]+)\s*$", cand["text"])
        assert m, cand
        decimals = reading.get("decimals", 2)
        assert reading.get(key) is None  # it really was unreadable
        assert Decimal(m.group(1)) == number(truth[key], decimals), (cid, cand["text"], truth[key])
        checked += 1
    assert checked, cid


# ---- break it on purpose: one wrong digit in one number -------------------------------------------------------

# Changing a digit in these cannot be seen by arithmetic, because nothing else on the receipt depends on it:
#  - a quantity when no unit price is printed, or the price is 0 (a free item): amount is all there is;
#  - paid or change when only one of the two is printed.
# Two more are a coincidence, not a gap: a unit price 1.70 -> 1.80 equals the line amount 1.80 exactly,
# and 1.80 -> 1.90 is within one cent of 1.91 (the tool allows a cent of rounding).
COINCIDENCE = {("sroie-007", ("items", 0, "price")), ("sroie-007", ("items", 1, "price"))}


def tens(value):
    s = str(value)
    ds = [i for i, c in enumerate(s) if c.isdigit()]
    i = ds[-2] if len(ds) >= 2 else ds[-1]
    return s[:i] + str((int(s[i]) + 1) % 10) + s[i + 1:]


def fields(reading):
    out = [(k,) for k in TOP if reading.get(k) is not None]
    for i, it in enumerate(reading["items"]):
        # a quantity is checked only through qty x price; with no price, or a price of 0, nothing depends on it
        has_price = it.get("price") not in (None, "0", "0.00")
        for k in ("price", "amount") + (("qty",) if has_price else ()):
            if it.get(k) is not None:
                out.append(("items", i, k))
    if reading.get("paid") is None or reading.get("change") is None:
        out = [f for f in out if f not in (("paid",), ("change",))]
    return out


def mutate(reading, field):
    m = copy.deepcopy(reading)
    if field[0] == "items":
        m["items"][field[1]][field[2]] = tens(m["items"][field[1]][field[2]])
    else:
        m[field[0]] = tens(m[field[0]])
    return m


COMPLETE = [i for i in IDS if CASES[i]["expect"]["ok"] and CASES[i]["expect"]["complete"]]


def test_a_wrong_digit_is_caught_in_every_number_that_can_be_cross_checked():
    tried = missed = 0
    for cid in COMPLETE:
        reading = CASES[cid]["reading"]
        for field in fields(reading):
            if (cid, field) in COINCIDENCE:
                continue
            tried += 1
            r = check_reading(mutate(reading, field))
            if r.ok and r.complete:
                missed += 1
                print("NOT CAUGHT:", cid, field)
    assert tried == 131  # the number the docs give
    assert missed == 0, f"{missed} of {tried}"


def test_the_same_wrong_digit_in_a_number_nothing_depends_on_is_not_caught_and_that_is_said_here():
    # 001: paid is printed, change is not. A wrong paid cannot be seen. The tool says why in a NOTE.
    reading = CASES["cord-001"]["reading"]
    r = check_reading(mutate(reading, ("paid",)))
    assert r.ok and any("nothing to compare" in f.text for f in r.findings)
    # a quantity without a printed unit price
    reading = CASES["cord-006"]["reading"]
    m = copy.deepcopy(reading)
    m["items"][0]["qty"] = "7"
    assert check_reading(m).ok


# 6 read as 8, 3 as 8, 1 as 7, 0 as 8, 5 as 6, 9 as 4 ... the way a blurred digit really gets misread
CONFUSION = {"6": "8", "8": "6", "3": "8", "1": "7", "0": "8", "5": "6", "9": "4", "2": "7", "7": "1", "4": "9"}


def test_blurred_digit_confusions_are_caught_except_where_the_change_is_inside_one_unit_of_rounding():
    tried = missed = 0
    for cid in COMPLETE:
        reading = CASES[cid]["reading"]
        for field in fields(reading):
            if (cid, field) in COINCIDENCE:
                continue
            value = reading[field[0]] if field[0] != "items" else reading["items"][field[1]][field[2]]
            for i, c in enumerate(str(value)):
                if c not in CONFUSION:
                    continue
                bad = str(value)[:i] + CONFUSION[c] + str(value)[i + 1:]
                if abs(int(digits(bad)) - int(digits(value))) <= 1:
                    continue  # one unit (one cent, one rupiah): inside the rounding the tool allows, by design
                m = copy.deepcopy(reading)
                if field[0] == "items":
                    m["items"][field[1]][field[2]] = bad
                else:
                    m[field[0]] = bad
                tried += 1
                try:
                    r = check_reading(m)
                except ValueError:
                    continue  # refused outright (for example a quantity turned into a non-number): also not silent
                if r.ok and r.complete:
                    missed += 1
                    print("NOT CAUGHT:", cid, field, value, "->", bad)
    assert tried == 503  # the number the docs give (131 + 503 = 634 in the README)
    assert missed == 0, f"{missed} of {tried}"


def test_a_change_of_one_unit_is_inside_the_rounding_allowance_by_design():
    # 4,545 read as 4,546 (one rupiah) is not an error: tills round every line, so the tool allows one unit.
    m = copy.deepcopy(CASES["cord-008"]["reading"])
    m["vat"] = "4,546"
    r = check_reading(m)
    assert r.ok and r.complete
    m["vat"] = "4,556"  # ten units: caught
    assert not check_reading(m).ok
