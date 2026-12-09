"""check_totals: does the arithmetic of a receipt add up? Used to catch a misread digit when a receipt
is copied from a photo. Every rule is tried both ways: the right numbers pass, one wrong digit is caught."""

import copy
import json
import subprocess
import sys
from decimal import Decimal

import pytest

from rtlprint import NOT_PRINTED, check_reading, check_totals

GOOD = {
    "items": [
        {"name": "Milk", "qty": "2", "price": "6.50", "amount": "13.00"},
        {"qty": "1", "price": "3.00", "amount": "3.00"},
        {"qty": "1", "price": "41.00", "amount": "41.00"},
        {"qty": "1", "price": "27.50", "amount": "27.50"},
        {"qty": "6", "price": "1.50", "amount": "9.00"},
    ],
    "subtotal": "81.30", "vat_rate": "15", "vat": "12.20", "total": "93.50", "paid": "100.00", "change": "6.50",
}


def statuses(report):
    return [(f.status, f.where) for f in report.findings]


def changed(**edits):
    data = copy.deepcopy(GOOD)
    for key, value in edits.items():
        data[key] = value
    return data


def with_item(index, **edits):
    data = copy.deepcopy(GOOD)
    data["items"][index].update(edits)
    return data


# ---- the right numbers pass -----------------------------------------------------------------------

def test_a_correct_receipt_passes_every_check():
    r = check_reading(GOOD)
    assert r.ok and r.complete
    assert {f.status for f in r.findings} == {"ok"}
    text = str(r)
    assert text.startswith("Receipt arithmetic: 10 fine, 0 wrong, 0 to confirm.")
    assert "2 x 6.50 = 13.00" in text and "5 amounts add up to 93.50" in text
    assert "15% VAT inside 93.50 = 81.30" in text and "paid 100.00 - total 93.50 = 6.50" in text


def test_text_numbers_float_numbers_and_decimal_agree():
    as_numbers = {"items": [{"qty": 2, "price": 6.5, "amount": 13}], "total": 13, "vat_rate": 15}
    as_text = {"items": [{"qty": "2", "price": "6.50", "amount": "13.00"}], "total": "13.00", "vat_rate": "15%"}
    as_decimal = {"items": [{"qty": Decimal(2), "price": Decimal("6.5"), "amount": Decimal(13)}], "total": Decimal("13.00")}
    texts = {str(check_reading(d)) for d in (as_numbers, as_text, as_decimal)}
    assert len(texts) == 1 and check_reading(as_text).ok


def test_arabic_digits_thousands_commas_and_decimal_marks_are_read():
    arabic = "".join(chr(0x660 + int(c)) if c.isdigit() else chr(0x66B) for c in "13.00")   # 13.00 in Arabic-Indic digits
    persian = "".join(chr(0x6F0 + int(c)) if c.isdigit() else "." for c in "13.00")
    for amount in (arabic, persian, "13.00", " 13.00 "):
        assert check_totals([{"qty": 2, "price": "6.50", "amount": amount}]).ok
    r = check_totals([{"amount": "1,250.50"}, {"amount": "749.50"}], total="2,000.00", vat_rate=0)
    assert r.complete and "add up to 2000.00" in str(r)


def test_prices_before_vat_are_checked_the_other_way_round():
    r = check_totals([{"qty": 2, "price": "50.00", "amount": "100.00"}], subtotal="100.00", vat="15.00",
                     total="115.00", prices_include_vat=False)
    assert r.complete, str(r)
    wrong = check_totals([{"qty": 2, "price": "50.00", "amount": "100.00"}], subtotal="100.00", vat="14.00",
                         total="115.00", prices_include_vat=False)
    assert ("mismatch", "VAT") in statuses(wrong) and ("mismatch", "total") in statuses(wrong)


def test_a_zero_rated_receipt():
    assert check_totals([{"amount": "10.00"}], total="10.00", subtotal="10.00", vat="0.00", vat_rate="0").complete


# ---- one wrong digit is caught ---------------------------------------------------------------------

@pytest.mark.parametrize("edit, where, lines_break", [
    (lambda: with_item(4, qty="8"), "item 5", False),          # a 6 read as an 8: only qty x price shows it
    (lambda: with_item(0, price="6.60"), "item 1", False),     # a price digit: same
    (lambda: with_item(2, amount="47.00"), "item 3", True),    # a guessed amount also breaks the sum of the lines
    (lambda: with_item(3, amount="27.80"), "item 4", True),
])
def test_a_misread_line_is_named(edit, where, lines_break):
    r = check_reading(edit())
    assert not r.ok
    assert (where, "mismatch") in [(w.split(" (")[0], s) for s, w in statuses(r)]
    assert (("mismatch", "lines") in statuses(r)) is lines_break
    assert "a digit was probably misread" in str(r)


@pytest.mark.parametrize("key, value, where", [
    ("total", "93.00", "lines"),
    ("subtotal", "81.00", "subtotal"),
    ("vat", "12.50", "VAT"),
    ("change", "6.00", "change"),
])
def test_a_wrong_total_subtotal_vat_or_change_is_caught(key, value, where):
    r = check_reading(changed(**{key: value}))
    assert ("mismatch", where) in statuses(r), str(r)
    assert not r.ok


def test_a_rounding_difference_of_a_cent_is_a_note_not_a_mistake():
    one = {"items": [{"amount": "10.00"}], "total": "10.00", "subtotal": "8.70", "vat": "1.31"}   # exact: 8.70 + 1.30
    r = check_reading(one)
    assert r.ok and ("note", "VAT") in statuses(r) and "normal when a till rounds each line" in str(r)
    assert not check_reading({**one, "vat": "1.35"}).ok                                         # five cents is not rounding
    exact = check_reading({**one, "vat": "1.30"})
    assert ("ok", "VAT") in statuses(exact)


def test_the_rounding_allowance_grows_with_the_number_of_lines():
    base = {"items": [{"amount": "1.00"}] * 6, "total": "6.00", "subtotal": "5.22"}     # 6.00 / 1.15 = 5.2174
    assert ("note", "VAT") in statuses(check_reading({**base, "vat": "0.80"}))          # 3 cents of rounding over 6 lines
    assert not check_reading({**base, "vat": "0.82"}).ok                                # 5 cents: no


# ---- a value that could not be read ---------------------------------------------------------------

def test_a_hidden_amount_is_missing_not_wrong_and_both_ways_are_shown():
    r = check_reading(with_item(2, amount=None))
    assert r.ok and not r.complete
    assert ("missing", "item 3") in statuses(r)
    text = str(r)
    assert "1 x 41.00 would be 41.00" in text and "both ways agree" in text and "ask the owner" in text


def test_a_hidden_amount_whose_two_ways_disagree_is_a_mismatch():
    r = check_reading({**with_item(2, amount=None, price="14.00")})      # price misread as well
    assert ("mismatch", "item 3") in statuses(r)
    assert "qty x price says 14.00 but the total says 41.00" in str(r)


def test_only_the_total_gives_the_hidden_amount_when_the_price_is_not_printed():
    r = check_totals([{"amount": "13.00"}, {"amount": None}], total="16.00", vat_rate=0)
    assert "its amount must be 3.00" in str(r)


def test_a_hidden_price_or_quantity_is_worked_out_only_when_it_comes_out_round():
    assert "price not read; 13.00 / 2 would be 6.50" in str(check_totals([{"qty": 2, "price": None, "amount": "13.00"}]))
    assert "is not a round price" in str(check_totals([{"qty": 3, "price": None, "amount": "10.00"}]))
    assert "quantity not read; 9.00 / 1.50 would be 6" in str(check_totals([{"qty": None, "price": "1.50", "amount": "9.00"}]))
    assert "two or more values are not read" in str(check_totals([{"qty": None, "price": None, "amount": "9.00"}]))


def test_an_unread_total_vat_or_paid_is_listed_with_a_candidate():
    r = check_reading(changed(vat=None, change=None))
    text = str(r)
    assert ("missing", "VAT") in statuses(r) and "would give 12.20" in text
    assert ("missing", "change") in statuses(r) and "100.00 - 93.50 would be 6.50" in text
    assert "ask the owner" in text and r.ok and not r.complete
    t = check_reading(changed(total=None))
    assert ("missing", "lines") in statuses(t) and "total is not read" in str(t)
    p = check_reading(changed(paid=None))
    assert "93.50 + change 6.50 would be 100.00" in str(p)


def test_two_hidden_amounts_cannot_be_worked_out():
    data = with_item(2, amount=None)
    data["items"][3]["amount"] = None
    assert "2 amounts are not read" in str(check_reading(data))


def test_a_key_left_out_is_not_printed_and_null_is_unreadable():
    only_total = check_totals([{"amount": "10.00"}], total="10.00", vat_rate=0)
    assert [f.where for f in only_total.findings] == ["item 1", "lines"] and only_total.complete
    unreadable = check_totals([{"amount": "10.00"}], total="10.00", vat_rate=0, subtotal=None)
    assert ("missing", "subtotal") in statuses(unreadable)
    assert check_totals([{"amount": "10.00"}], total=NOT_PRINTED, vat_rate=0).findings[-1].where == "item 1"
    assert "not read" in str(check_totals([{"price": "5.00", "amount": None}]))


# ---- bad input is a clear ValueError, never anything else ----------------------------------------

@pytest.mark.parametrize("data, part", [
    ({"items": [{"amount": "13.00 SAR"}]}, "write only the digits"),
    ({"items": [{"amount": "12,50"}]}, "a comma only to group thousands"),
    ({"items": [{"amount": "1.234"}]}, "at most 2 decimals"),
    ({"items": [{"amount": True}]}, "number or null"),
    ({"items": [{"amount": "NaN"}]}, "must be a number"),
    ({"items": [{"amount": float("nan")}]}, "real number"),
    ({"items": [{"amount": float("inf")}]}, "real number"),
    ({"items": [{"amount": "99999999999"}]}, "too large"),
    ({"items": [{"amount": [1]}]}, "number or null"),
    ({"items": [{"qty": "1.23456", "amount": "1.00"}]}, "at most 4 decimals"),
    ({"items": [{}]}, "needs an 'amount'"),
    ({"items": [{"amount": "1", "qtty": 2}]}, "did you mean 'qty'"),
    ({"items": ["13.00"]}, "must be an object"),
    ({"items": []}, "at least one line"),
    ({"items": "13.00"}, "at least one line"),
    ({"itms": []}, "did you mean 'items'"),
    ({"total": "1"}, "needs 'items'"),
    ({"items": [{"amount": "1"}], "vat_rate": "150"}, "0 to 100"),
    ({"items": [{"amount": "1"}], "vat_rate": "abc"}, "vat_rate"),
    ({"items": [{"amount": "1"}], "prices_include_vat": "yes"}, "true or false"),
    ({"items": [{"amount": "1"}], "total": "ten"}, "total must be a number"),
])
def test_bad_input_is_refused_with_a_reason(data, part):
    with pytest.raises(ValueError, match=part):
        check_reading(data)


def test_junk_in_any_field_never_gives_anything_but_a_value_error():
    junk = [None, True, False, "", " ", "abc", "1e5", "-", "0x10", [], {}, [1], {"a": 1}, 1e400, -1, 0, 10**12, "١٢٣", "1" * 40]
    for key in ("subtotal", "vat", "total", "paid", "change", "vat_rate"):
        for value in junk:
            try:
                check_reading({"items": [{"qty": 1, "price": "1.00", "amount": "1.00"}], key: value})
            except ValueError:
                pass
    for key in ("qty", "price", "amount"):
        for value in junk:
            try:
                check_reading({"items": [{"qty": 1, "price": "1.00", "amount": "1.00", key: value}]})
            except ValueError:
                pass


def test_negative_amounts_such_as_a_discount_line_are_fine():
    r = check_totals([{"amount": "20.00"}, {"name": "Discount", "amount": "-5.00"}], total="15.00", vat_rate=0)
    assert r.complete and "add up to 15.00" in str(r)


# ---- the command line -----------------------------------------------------------------------------

def run_cli(tmp_path, data):
    path = tmp_path / "reading.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return subprocess.run([sys.executable, "-m", "rtlprint", "totals", str(path)], capture_output=True, timeout=60)


def test_cli_exit_codes_and_utf8(tmp_path):
    named = copy.deepcopy(GOOD)
    named["items"][0]["name"] = "حليب / Milk"
    ok = run_cli(tmp_path, named)
    assert ok.returncode == 0 and "حليب / Milk".encode() in ok.stdout
    wrong = run_cli(tmp_path, with_item(4, qty="8"))
    assert wrong.returncode == 1 and b"MISMATCH" in wrong.stdout
    unread = run_cli(tmp_path, with_item(2, amount=None))
    assert unread.returncode == 0 and b"MISSING" in unread.stdout          # not read is not wrong
    bad = run_cli(tmp_path, {"items": [{"amount": "13.00 SAR"}]})
    assert bad.returncode == 2 and b"write only the digits" in bad.stderr and b"Traceback" not in bad.stderr
    missing = subprocess.run([sys.executable, "-m", "rtlprint", "totals", str(tmp_path / "nope.json")], capture_output=True)
    assert missing.returncode == 2 and b"Traceback" not in missing.stderr
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", "rtlprint", "totals", str(broken)], capture_output=True)
    assert result.returncode == 2 and b"Traceback" not in result.stderr
