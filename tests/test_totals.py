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


# ---- what real photos needed (9 Dec 2026: CORD and SROIE receipts, see tests/real_photos) ------------

IDR = {  # whole amounts, VAT added on top, as on Indonesian receipts
    "decimals": 0, "items": [{"name": "Cake", "qty": "1", "amount": "45,455"}],
    "subtotal": "45,455", "vat": "4,545", "vat_rate": "10", "prices_include_vat": False, "total": "50,000",
}


def test_a_receipt_with_whole_amounts_rounds_to_whole_units():
    r = check_reading(IDR)
    assert r.ok and r.complete
    assert any(f.status == "note" and f.where == "VAT" for f in r.findings)  # 4545.5 printed as 4545
    assert "4545" in str(r) and "4545.00" not in str(r)  # printed without decimals


def test_whole_amounts_without_decimals_0_are_flagged_with_the_hint():
    data = {k: v for k, v in IDR.items() if k != "decimals"}
    r = check_reading(data)
    vat = next(f for f in r.findings if f.where == "VAT")
    assert vat.status == "mismatch" and "set decimals to 0" in vat.text


def test_a_hint_about_decimals_is_not_given_when_an_amount_has_cents():
    data = {k: v for k, v in IDR.items() if k != "decimals"} | {"vat": "4,545.30"}
    vat = next(f for f in check_reading(data).findings if f.where == "VAT")
    assert vat.status == "mismatch" and "decimals" not in vat.text


def test_a_wrong_digit_is_still_caught_on_a_whole_amount_receipt():
    r = check_reading(IDR | {"vat": "4,645"})
    assert not r.ok


def test_a_dot_used_as_a_thousands_mark_is_explained():
    with pytest.raises(ValueError, match="thousands mark.*43636"):
        check_reading({"items": [{"amount": "43.636"}], "total": "43.636"})
    with pytest.raises(ValueError, match="no decimals"):
        check_reading({"decimals": 0, "items": [{"amount": "4.5"}]})


@pytest.mark.parametrize("value", [1, 3, "0", True, None, 3.0, 2.0])
def test_decimals_is_0_or_2_only(value):
    with pytest.raises(ValueError, match="decimals must be 2"):
        check_reading({"items": [{"amount": "1"}], "decimals": value})


SERVICE = {  # a restaurant: service charge, then VAT on subtotal + service (a real Seoul-style BBQ receipt)
    "decimals": 0, "items": [{"qty": "2", "amount": "194,000"}, {"qty": "1", "amount": "75,000"}, {"qty": "1", "amount": "100,000"}],
    "subtotal": "369,000", "service": "18,450", "vat": "38,745", "vat_rate": "10", "prices_include_vat": False,
    "total": "426,195",
}


def test_a_service_charge_is_in_the_vat_base_and_in_the_total():
    r = check_reading(SERVICE)
    assert r.complete and r.count("mismatch") == 0
    assert "service 18450" in str(r)


def test_a_service_charge_that_is_left_out_makes_vat_and_total_disagree():
    data = {k: v for k, v in SERVICE.items() if k != "service"}
    r = check_reading(data)
    assert r.count("mismatch") == 2


def test_vat_not_charged_on_the_service_line():
    data = SERVICE | {"vat": "36,900", "total": "424,350", "vat_on_service": False}
    assert check_reading(data).complete
    # the default says what to try when VAT disagrees because of the service line
    wrong = check_reading(SERVICE | {"vat": "36,900"})
    assert "vat_on_service false" in str(wrong)


def test_a_wrong_service_amount_is_caught():
    assert not check_reading(SERVICE | {"service": "18,540"}).ok


def test_an_unread_service_charge_is_listed_and_nothing_that_depends_on_it_is_called_wrong():
    r = check_reading(SERVICE | {"service": None})
    assert r.ok and not r.complete
    assert ("missing", "service") in statuses(r)
    assert not any(f.where in ("VAT", "total") for f in r.findings)


def test_a_discount_comes_off_before_vat():
    data = {"items": [{"amount": "100.00"}], "subtotal": "100.00", "discount": "10.00", "vat": "13.50",
            "vat_rate": "15", "prices_include_vat": False, "total": "103.50"}
    assert check_reading(data).complete
    assert not check_reading(data | {"vat": "15.00", "total": "105.00"}).ok


def test_a_rounding_line_keeps_its_sign_and_an_unread_one_gets_a_candidate():
    data = {"items": [{"amount": "52.84"}], "subtotal": "52.84", "vat": "3.17", "vat_rate": "6",
            "prices_include_vat": False, "rounding": "-0.01", "total": "56.00"}
    assert check_reading(data).complete
    assert not check_reading(data | {"rounding": "0.01"}).ok  # the sign matters
    r = check_reading(data | {"rounding": None})
    cand = next(f for f in r.findings if f.where == "rounding" and "would be" in f.text)
    assert "-0.01" in cand.text


def test_rounding_and_discount_with_vat_inside_the_prices():
    data = {"items": [{"amount": "10.00"}, {"amount": "5.00"}], "discount": "1.00", "rounding": "0.02",
            "total": "14.02", "vat_rate": "0"}
    assert check_reading(data).complete
    assert not check_reading(data | {"total": "15.02"}).ok


def test_a_unit_price_before_vat_with_the_amount_after_it_is_a_note_not_a_mistake():
    data = {"items": [{"qty": "1", "price": "1.70", "amount": "1.80"}, {"qty": "1", "price": "3.50", "amount": "3.71"}],
            "subtotal": "5.20", "vat": "0.31", "vat_rate": "6", "total": "5.51"}
    r = check_reading(data)
    assert r.ok
    assert [f.status for f in r.findings if f.where.startswith("item")] == ["note", "note"]
    # a real misread still fails: 1.70 x 1.06 is 1.80, not 1.90
    wrong = check_reading(data | {"items": [{"qty": "1", "price": "1.70", "amount": "1.90"}, data["items"][1]]})
    assert not wrong.ok


def test_no_vat_receipt_with_the_default_rate_gets_a_hint():
    r = check_reading({"items": [{"amount": "23000"}], "subtotal": "23000", "total": "23000", "decimals": 0})
    assert not r.ok and "set vat_rate to 0" in str(r)
    assert check_reading({"items": [{"amount": "23000"}], "subtotal": "23000", "total": "23000",
                          "decimals": 0, "vat_rate": "0"}).complete


def test_an_unread_total_shows_what_the_lines_add_up_to():
    r = check_reading({"decimals": 0, "items": [{"amount": "25,000"}, {"amount": "38,000"}], "total": None})
    assert "63000" in str(r) and not r.complete


def test_an_unread_price_and_amount_give_a_price_candidate_when_the_quantity_is_known():
    r = check_reading({"items": [{"qty": "4", "price": None, "amount": None}], "subtotal": "52.84", "vat": "3.17",
                       "vat_rate": "6", "prices_include_vat": False, "total": "56.00"})
    assert "price would be 13.21" in str(r)


def test_a_wrong_mismatch_message_says_what_to_do_when_the_digits_are_right():
    text = str(check_reading(with_item(0, amount="14.00")))
    assert "Do not change a number just to make it add up" in text
    assert "tell the owner" in text


def test_every_key_of_a_reading_is_in_the_mcp_schema_and_the_guide():
    from pathlib import Path

    from rtlprint import mcp_server, totals

    assert set(mcp_server.READING_SCHEMA["properties"]) == set(totals._KEYS)
    guide = (Path(__file__).resolve().parent.parent / "src" / "rtlprint" / "guide.md").read_text(encoding="utf-8")
    for key in totals._KEYS:
        assert f"`{key}`" in guide or f'"{key}"' in guide, key


@pytest.mark.parametrize("value", ["no", "false", 0, 1, None])
def test_vat_on_service_is_true_or_false_only(value):
    with pytest.raises(ValueError, match="vat_on_service must be true or false"):
        check_reading({"items": [{"amount": "1"}], "vat_on_service": value})


def test_paid_or_change_printed_with_a_minus_gets_a_hint():
    base = {"items": [{"amount": "6.00"}], "total": "6.00", "vat_rate": "0"}
    for paid, change in (("-10.00", "4.00"), ("10.00", "-4.00")):
        r = check_reading(base | {"paid": paid, "change": change})
        assert not r.ok and "written as positive numbers" in str(r)
    assert check_reading(base | {"paid": "10.00", "change": "4.00"}).complete
    assert "written as positive" not in str(check_reading(base | {"paid": "10.00", "change": "5.00"}))


# ---- two same-price items with their quantities swapped (a reader's question, 15 Dec 2026) ----------------
# Truth: 2 teas and 1 coffee, 3.00 each, total 9.00. The AI reads 1 tea and 2 coffees.
# The sums cannot see it: 1 x 3.00 + 2 x 3.00 is still 9.00. Only the printed line totals can.

def test_swapped_quantities_of_two_same_price_items_are_caught_when_line_totals_are_printed():
    swapped = [{"name": "tea", "qty": 1, "price": "3.00", "amount": "6.00"},
               {"name": "coffee", "qty": 2, "price": "3.00", "amount": "3.00"}]
    r = check_totals(swapped, total="9.00", vat_rate="0")
    assert not r.ok
    assert [f.where for f in r.findings if f.status == "mismatch"] == ["item 1 (tea)", "item 2 (coffee)"]
    assert ("ok", "lines") in statuses(r)  # the lines still add up to the total: only the line totals gave it away


def test_swapped_quantities_are_to_confirm_when_the_receipt_prints_no_line_totals():
    unread = [{"name": "tea", "qty": 1, "price": "3.00", "amount": None},
              {"name": "coffee", "qty": 2, "price": "3.00", "amount": None}]
    r = check_totals(unread, total="9.00", vat_rate="0")
    assert r.ok and not r.complete and r.count("missing") == 3 and r.count("ok") == 0


def test_swapped_quantities_pass_when_the_line_totals_are_filled_in_from_quantity_times_price():
    # The gap, said here: an amount worked out from the same wrong quantity can never disagree with it.
    filled = [{"name": "tea", "qty": 1, "price": "3.00", "amount": "3.00"},
              {"name": "coffee", "qty": 2, "price": "3.00", "amount": "6.00"}]
    r = check_totals(filled, total="9.00", vat_rate="0")
    assert r.ok and r.complete
