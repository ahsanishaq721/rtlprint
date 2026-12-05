import json
import warnings

import pytest
from PIL import Image

from rtlprint import QRTooSmallWarning, Receipt, TemplateError, from_dict, zatca
from rtlprint.cli import main
from rtlprint.escpos import job

zxingcpp = pytest.importorskip("zxingcpp", reason="zxing-cpp reads QR codes back (pip install -e '.[dev]')")

ZATCA = dict(seller="مقهى النخلة", vat_number="300123456700003", timestamp="2026-12-05T10:30:00Z", total="48.50", vat="6.33")


def scan(image: Image.Image) -> list[str]:
    return [r.text for r in zxingcpp.read_barcodes(image.convert("L")) if r.format == zxingcpp.BarcodeFormat.QRCode]


def image_from_escpos(data: bytes) -> Image.Image:
    """Read our own GS v 0 raster bands back into an image (white page, black dots)."""
    assert data.startswith(b"\x1b@")
    i, bands, width = 2, [], 0
    while data[i : i + 4] == b"\x1dv0\x00":
        wb = data[i + 4] | data[i + 5] << 8
        h = data[i + 6] | data[i + 7] << 8
        body = data[i + 8 : i + 8 + wb * h]
        band = Image.frombytes("1", (wb * 8, h), body).point(lambda v: 255 - v).convert("1")  # set bit = black dot
        bands.append(band)
        width = wb * 8
        i += 8 + wb * h
    page = Image.new("1", (width, sum(b.height for b in bands)), 1)
    y = 0
    for b in bands:
        page.paste(b, (0, y))
        y += b.height
    return page


@pytest.mark.parametrize("paper", ["58mm", "80mm", 512])
@pytest.mark.parametrize("data", ["https://example.com/r/123", "رقم الطلب ١٢٣ / Order 123", "x" * 300])
def test_a_plain_qr_scans_back_to_the_same_text(paper, data):
    r = Receipt(paper=paper).title("Palm Cafe").qr(data)
    assert scan(r.image()) == [data]


@pytest.mark.parametrize("paper", ["58mm", "80mm"])
def test_zatca_qr_scans_back_and_decodes(paper):
    r = Receipt(paper=paper).title("مقهى النخلة").zatca_qr(**ZATCA)
    (text,) = scan(r.image())
    assert text == zatca.encode(**ZATCA)
    assert zatca.decode(text) == {"seller": "مقهى النخلة", "vat_number": "300123456700003",
                                  "timestamp": "2026-12-05T10:30:00Z", "total": "48.50", "vat": "6.33"}


def test_the_printer_bytes_carry_the_same_qr():
    r = Receipt(paper="58mm").text("hello").zatca_qr(**ZATCA).text("bye")
    assert scan(image_from_escpos(r.escpos())) == [zatca.encode(**ZATCA)]


def test_phase_2_sized_payload_scans_on_58mm_without_a_warning():
    big = dict(invoice_hash=bytes(32), signature=bytes(range(71)), public_key=bytes(range(88)), ca_signature=bytes(range(70)))
    r = Receipt(paper="58mm")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        r.zatca_qr(**ZATCA, **big)
    assert scan(r.image()) == [zatca.encode(**ZATCA, **big)]


def test_squares_are_whole_dots_and_the_qr_is_as_big_as_it_fits():
    img = Receipt(paper="80mm").qr("https://example.com/r/123").image()
    black = [x for x in range(img.width) for y in range(img.height) if img.getpixel((x, y)) == 0]
    width = max(black) - min(black) + 1
    assert width % 6 == 0 and 6 * 21 <= width <= 6 * 29  # 6 dots per square, a version 1 to 3 symbol


def test_the_symbol_is_pure_black_and_white_and_always_fits_the_paper_with_white_around_it():
    from rtlprint import qr

    for width in (384, 576):
        for n in (1, 100, 400, 700):  # the fit rounds down in steps; 400 on 58 mm is a size where a wrong formula changes the result
            sym = qr.build("y" * n, width)
            assert set(sym.image().tobytes()) <= {0, 255}  # no grey from smoothing
            assert (sym.modules + 2) * sym.scale <= width  # at least one square of white on each side


def test_too_much_data_for_the_paper_warns_instead_of_printing_a_code_that_will_not_scan():
    with pytest.warns(QRTooSmallWarning, match="may not scan"):
        Receipt(paper="58mm").qr("x" * 1600)


def test_error_level_drops_to_L_only_when_that_keeps_squares_big_enough():
    from rtlprint import qr

    big = "y" * 1300  # on 58 mm: level M gives 2-dot squares, level L gives 3-dot squares
    assert (qr.build(big, 384).error, qr.build(big, 384).scale) == ("L", 3)
    mid = "y" * 700  # M gives 3 dots, L gives 4: L wins, because 4 dots scan with more safety than 3
    assert (qr.build(mid, 384).error, qr.build(mid, 384).scale) == ("L", 4)
    assert qr.build("y" * 100, 384).error == "M"  # no need to give up protection
    with pytest.warns(QRTooSmallWarning):
        assert qr.build(big, 384, error="M").error == "M"  # an explicit level is never changed


def test_alignment_follows_the_receipt_direction():
    def left_edge(direction, align):
        img = Receipt(paper="80mm", direction=direction).qr("https://example.com/r/123", align=align).image()
        xs = [x for x in range(img.width) for y in range(img.height) if img.getpixel((x, y)) == 0]
        return min(xs), max(xs)

    margin = Receipt(paper="80mm").margin
    lo, hi = left_edge("ltr", "start")
    assert lo == margin  # exactly at the left margin
    lo, hi = left_edge("rtl", "start")
    assert hi == 576 - margin - 1  # "start" of a right-to-left receipt is the right side
    lo, hi = left_edge("ltr", "center")
    assert abs((lo + hi) / 2 - 287.5) <= 1


def test_a_fixed_size_is_rounded_down_to_whole_squares():
    img = Receipt(paper="80mm").qr("https://example.com/r/123", size=150).image()
    xs = [x for x in range(img.width) for y in range(img.height) if img.getpixel((x, y)) == 0]
    assert 140 <= max(xs) - min(xs) + 1 <= 150


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"data": ""}, "some data"),
        ({"data": "a", "error": "Z"}, "error must be"),
        ({"data": "a", "size": 5}, "smaller than"),
        ({"data": "a", "size": 0}, "size must be"),
        ({"data": "a", "align": "left"}, "align must be"),
        ({"data": 123}, "text or bytes"),
    ],
)
def test_bad_qr_arguments_fail_at_the_call(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Receipt().qr(**kwargs)


def test_data_that_cannot_fit_the_paper_at_all_is_an_error():
    with pytest.raises(ValueError, match="does not fit"):
        Receipt(paper=96).qr("z" * 1000)
    with pytest.raises(ValueError, match="too much data"):
        Receipt().qr("z" * 5000)


def test_bytes_are_accepted():
    assert scan(Receipt().qr(b"abc123").image()) == ["abc123"]


def test_bad_zatca_values_fail_when_the_line_is_added():
    with pytest.raises(zatca.ZatcaError, match="15 digits"):
        Receipt().zatca_qr(**{**ZATCA, "vat_number": "1"})
    with pytest.raises(TypeError):
        Receipt().zatca_qr(**ZATCA, signing_key=b"x")  # unknown name: no silent ignore


# ---- JSON templates and the CLI -------------------------------------------------------


def test_template_with_both_qr_kinds_matches_the_python_api():
    data = {"paper": "80mm", "direction": "rtl", "lines": [
        {"title": "مقهى النخلة"},
        {"qr": "https://example.com/r/123", "align": "start"},
        {"zatca_qr": ZATCA},
    ]}
    built = from_dict(data).image()
    by_hand = Receipt("80mm", "rtl").title("مقهى النخلة").qr("https://example.com/r/123", align="start").zatca_qr(**ZATCA).image()
    assert built.tobytes() == by_hand.tobytes()
    assert scan(built) == ["https://example.com/r/123", zatca.encode(**ZATCA)]


@pytest.mark.parametrize(
    "line, message",
    [
        ({"qr": ""}, r"lines\[0\].qr must be"),
        ({"qr": ["a"]}, r"lines\[0\].qr must be"),
        ({"qr": "a", "colour": 1}, "unknown options"),
        ({"zatca_qr": "text"}, r"lines\[0\].zatca_qr must be an object"),
        ({"zatca_qr": {**ZATCA, "tax": 1}}, "unknown fields"),
        ({"zatca_qr": {"seller": "A"}}, "missing fields"),
        ({"zatca_qr": {**ZATCA, "vat_number": "1"}}, r"lines\[0\]: vat_number"),
        ({"zatca_qr": {**ZATCA}, "size": 2}, r"lines\[0\]: size"),
    ],
)
def test_template_errors_name_the_line(line, message):
    with pytest.raises(TemplateError, match=message):
        from_dict({"lines": [line]})


def test_cli_zatca_qr_and_decode_round_trip(capsys):
    args = ["zatca-qr", "--seller", "Palm Cafe", "--vat-number", "300123456700003", "--time", "2026-12-05T10:30:00Z",
            "--total", "48.5", "--vat", "6.33"]
    assert main(args) == 0
    text = capsys.readouterr().out.strip()
    assert text == zatca.encode("Palm Cafe", "300123456700003", "2026-12-05T10:30:00Z", "48.50", "6.33")
    assert main(["zatca-decode", text]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == "48.50"


def test_cli_reports_bad_input_with_exit_code_2(capsys):
    bad = ["zatca-qr", "--seller", "A", "--vat-number", "12", "--time", "2026-12-05T10:30:00Z", "--total", "1", "--vat", "0"]
    assert main(bad) == 2 and "15 digits" in capsys.readouterr().err
    assert main(bad + ["--no-vat-check"]) == 0
    capsys.readouterr()
    assert main(["zatca-decode", "%%%"]) == 2 and "Base64" in capsys.readouterr().err
