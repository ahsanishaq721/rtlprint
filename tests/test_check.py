import json
import sys
import warnings

import pytest

from rtlprint import QRTooSmallWarning, Receipt, load
from rtlprint.check import RISKY, SAFE, TIGHT
from rtlprint.cli import main

pytest.importorskip("zxingcpp", reason="the scan-check needs zxing-cpp (pip install 'rtlprint[check]')")

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def verdicts(receipt):
    return [i.verdict for i in receipt.check().items]


def test_the_example_receipt_is_safe():
    report = load(ROOT / "examples" / "cafe_ar_en.json").check()
    assert [i.verdict for i in report.items] == [SAFE] and report.ok and report.safe
    assert report.items[0].dots == 6 and report.items[0].modules == 41


def test_a_receipt_without_qr_codes_is_fine():
    report = Receipt().text("hello").check()
    assert report.items == [] and report.ok and "No QR codes" in str(report)


def test_squares_of_two_dots_are_risky_and_the_advice_says_what_to_do():
    with pytest.warns(QRTooSmallWarning):
        r = Receipt(paper="58mm").qr("x" * 1600)
    report = r.check()
    item = report.items[0]
    assert item.verdict == RISKY and not report.ok
    assert item.dots == 2 and "wider paper" in item.advice and "error='L'" in item.advice


def test_three_dots_are_tight_not_safe_not_risky():
    r = Receipt(paper="58mm").qr("y" * 1100)  # a lot of text on 58 mm paper: 3 dots even at level L
    item = r.check().items[0]
    assert item.dots == 3 and item.verdict == TIGHT
    assert r.check().ok and not r.check().safe
    assert "very dark or very light" in item.advice


def test_four_dots_and_more_are_safe():
    assert verdicts(Receipt(paper="58mm").qr("y" * 400)) == [SAFE]  # 77 squares, 4 dots
    assert verdicts(Receipt(paper="80mm").qr("y" * 400)) == [SAFE]


def test_each_code_gets_its_own_verdict_in_receipt_order():
    r = Receipt(paper="58mm").qr("https://example.com/r/1").qr("y" * 1100)
    assert verdicts(r) == [SAFE, TIGHT]


def test_two_equal_codes_are_matched_one_to_one():
    r = Receipt(paper="80mm").qr("same").space(30).qr("same")
    assert verdicts(r) == [SAFE, SAFE]


def test_matching_is_one_to_one_when_the_reader_finds_fewer_codes_than_expected(monkeypatch):
    from collections import Counter

    from rtlprint import check

    monkeypatch.setattr(check, "_found", lambda zxing, img: Counter({b"a": 1, b"b": 2}))
    assert check._passes(None, None, [b"a", b"a", b"b", b"c", b"b", b"b"]) == [True, False, True, False, True, False]


def test_a_code_that_is_not_on_the_receipt_is_reported_not_ignored():
    r = Receipt().qr("hello")
    r._qrs.append((b"something that was never drawn", r._qrs[0][1]))
    report = r.check()
    assert [i.verdict for i in report.items] == [SAFE, RISKY]
    assert "does not scan even as a clean picture" in report.items[1].advice


def test_report_text_is_short_and_says_it_is_a_simulation():
    text = str(Receipt().qr("hello").check())
    assert text.startswith("QR 1: SAFE") and "simulation" in text and len(text.splitlines()) == 2


def test_missing_qr_reader_gives_a_clear_message(monkeypatch):
    monkeypatch.setitem(sys.modules, "zxingcpp", None)  # makes "import zxingcpp" fail
    with pytest.raises(ImportError, match=r'pip install "rtlprint\[check\]"'):
        Receipt().qr("hello").check()


def test_the_check_does_not_change_the_receipt():
    r = Receipt().qr("hello").text("x")
    before = r.png()
    r.check()
    assert r.png() == before


# ---- command line --------------------------------------------------------------------


def write(tmp_path, lines, paper="58mm"):
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"paper": paper, "lines": lines}), encoding="utf-8")
    return str(p)


def test_cli_check_exit_codes(tmp_path, capsys):
    good = write(tmp_path, [{"title": "x"}, {"qr": "https://example.com/r/1"}])
    assert main(["check", good]) == 0 and "SAFE" in capsys.readouterr().out
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        bad = write(tmp_path, [{"qr": "x" * 1600}])
        assert main(["check", bad]) == 1
    assert "RISKY" in capsys.readouterr().out
    assert main(["check", str(tmp_path / "missing.json")]) == 2 and "file not found" in capsys.readouterr().err


def test_cli_check_without_the_reader(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(sys.modules, "zxingcpp", None)
    assert main(["check", write(tmp_path, [{"qr": "hello"}])]) == 2
    assert "rtlprint[check]" in capsys.readouterr().err
