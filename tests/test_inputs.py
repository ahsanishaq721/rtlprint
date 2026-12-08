"""Bad input from people, n8n flows and AI agents: every mistake must come back as a clear
message at the call (ValueError, or TemplateError for templates), never as a Python crash from
deep inside, a silent wrong print or a receipt kilometres long."""

import base64
import io
import json
import math
import time
import warnings

import pytest
from PIL import Image

from rtlprint import LookalikeWarning, Receipt, TemplateError, from_dict, load
from rtlprint.receipt import MAX_PIXELS, MIN_FONT_DOTS


def _png_data_uri() -> str:
    img = Image.new("L", (40, 40), 255)
    img.paste(0, (10, 10, 30, 30))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


LOGO = _png_data_uri()
ZATCA = {"seller": "Palm Cafe", "vat_number": "300123456700003", "timestamp": "2026-12-05T10:30:00Z", "total": "48.50", "vat": "6.33"}


def render(data, **kw):
    return from_dict(data, **kw).image()


# ---- the mistakes found on 8 Dec 2026, each with the message it must give ---------------------

@pytest.mark.parametrize(
    "data, message",
    [
        ({"line_spacing": -3, "lines": [{"text": "x"}]}, "line_spacing must be between 0.8 and 3"),
        ({"line_spacing": "wide", "lines": [{"text": "x"}]}, "line_spacing must be a number"),
        ({"line_spacing": "nan", "lines": [{"text": "x"}]}, "real number"),
        ({"lines": [{"text": "x", "scale": "big"}]}, r"lines\[0\]: scale must be a number"),
        ({"lines": [{"text": "x", "scale": 0}]}, r"scale 0 makes the text 0 dots tall"),
        ({"lines": [{"text": "x", "scale": -1}]}, "scale must be 0 or more"),
        ({"lines": [{"text": "x", "scale": 500}]}, "use a scale from"),
        ({"lines": [{"text": "x", "scale": 0.2}]}, r"scale 0.2 makes the text 5 dots tall; on this paper use a scale from 0.38"),
        ({"lines": [{"space": 200000}]}, "m of paper"),
        ({"lines": [{"space": None}]}, "space must be a number of dots"),
        ({"lines": [{"space": -5}]}, "space must be 0 or more"),
        ({"lines": [{"text": "x", "bold": "yes"}]}, "bold must be true or false"),
        ({"lines": [{"text": True}]}, "text must be text or a number"),
        ({"lines": [{"row": ["a", False]}]}, "row cell 2 must be text or a number"),
        ({"lines": [{"row": ["a", "b", "c"], "widths": "abc"}]}, "widths needs a list of 3"),
        ({"lines": [{"row": ["a", "b"], "widths": [1, "x"]}]}, r"widths\[1\] must be a number"),
        ({"lines": [{"row": ["a", "b"], "widths": [1, 0]}]}, "positive numbers"),
        ({"lines": [{"qr": "x", "size": "big"}]}, "size must be a number"),
        ({"lines": [{"divider": 5}]}, "divider style must be one of dashed, solid, double"),
        ({"lines": [{"divider": "dotted"}]}, "divider style"),
        ({"margin": -50, "lines": [{"text": "x"}]}, "margin must be 0 or more"),
        ({"threshold": True, "lines": [{"text": "x"}]}, "threshold must be a number"),
        ({"threshold": 300, "lines": [{"text": "x"}]}, "threshold must be between 1 and 255"),
        ({"font_size": 4, "lines": [{"text": "x"}]}, f"font_size must be between {MIN_FONT_DOTS}"),
        ({"direction": "up", "lines": [{"text": "x"}]}, "direction must be one of rtl, ltr"),
        ({"paper": 80, "lines": [{"text": "x"}]}, "did you mean '80mm'"),
        ({"paper": "85mm", "lines": [{"text": "x"}]}, "did you mean '58mm'|did you mean '80mm'"),
        ({"lines": [{"txt": "x"}]}, "did you mean 'text'"),
        ({"lines": [{"text": "x", "allign": "center"}]}, "did you mean 'align'.*allowed: align, bold, scale"),
        ({"lines": [{"text": "x", "align": "left"}]}, "start is the right side of this receipt"),
        ({"direction": "ltr", "lines": [{"text": "x", "align": "right"}]}, "start is the left side of this receipt"),
        ({"lines": [{"text": "x", "align": "centre"}]}, "use 'center'"),
        ({"lines": [{"logo": LOGO, "dither": "flyod"}]}, "did you mean 'floyd'"),
        ({"lines": [{"logo": LOGO, "invert": "no"}]}, "invert must be true or false"),
        ({"lines": [{"zatca_qr": {**ZATCA, "vat_numbr": "1"}}]}, "did you mean 'vat_number'"),
        ({"lines": [{"zatca_qr": {**ZATCA, "vat_amount": "1"}}]}, "allowed: seller, vat_number, timestamp, total, vat"),
        ({"papr": "58mm", "lines": [{"text": "x"}]}, "did you mean 'paper'"),
        ({"lines": [{"text": "x", "row": ["a", "b"]}]}, "put each in its own line"),
    ],
)
def test_each_mistake_gets_a_message_that_says_what_to_fix(data, message):
    with pytest.raises(TemplateError, match=message):
        render(data)


def test_every_problem_is_listed_at_once():
    data = {"lines": [{"text": "ok"}, {"text": "x", "scale": 0}, {"txt": "y"}, {"space": -1}, {"text": "fine"}]}
    with pytest.raises(TemplateError) as info:
        from_dict(data)
    errors = info.value.errors
    assert [e.split(":")[0].split(" ")[0] for e in errors] == ["lines[1]", "lines[2]", "lines[3]"]
    assert str(info.value).startswith("3 problems in the template:\n- lines[1]")


def test_a_bad_paper_stops_before_the_lines_are_checked():
    # line checks depend on the paper (QR fit, logo width), so they wait until the paper is right
    with pytest.raises(TemplateError) as info:
        from_dict({"paper": "57mm", "font": 1, "lines": [{"txt": "x"}]})
    assert len(info.value.errors) == 2 and "unknown paper" in str(info.value) and "'font'" in str(info.value)


def test_a_long_list_of_problems_is_cut_in_the_message_but_kept_in_errors():
    with pytest.raises(TemplateError) as info:
        from_dict({"lines": [{"txt": i} for i in range(30)]})
    assert len(info.value.errors) == 30
    assert "and 10 more" in str(info.value)


# ---- what JSON from forms, n8n and agents often looks like: accepted, and meant the same ----

def test_true_false_as_text_mean_the_same_as_true_false():
    def pic(bold):
        return render({"lines": [{"text": "Total 12.50", "bold": bold}]}).tobytes()

    assert pic("false") == pic(False)  # before 8 Dec, "false" printed BOLD (any text is truthy)
    assert pic("TRUE") == pic(True) != pic(False)


def test_numbers_as_text_mean_the_same_as_numbers():
    as_text = {"font_size": "24", "line_spacing": "1.2", "lines": [
        {"text": "x", "scale": "1.5"}, {"space": "12"}, {"row": ["a", "b", "c"], "widths": ["3", "1", "1"]}, {"qr": "q", "size": "200"}]}
    as_numbers = {"font_size": 24, "line_spacing": 1.2, "lines": [
        {"text": "x", "scale": 1.5}, {"space": 12}, {"row": ["a", "b", "c"], "widths": [3, 1, 1]}, {"qr": "q", "size": 200}]}
    assert render(as_text).tobytes() == render(as_numbers).tobytes()


def test_paper_and_direction_ignore_case_and_spaces():
    plain = render({"paper": "58mm", "direction": "rtl", "lines": [{"text": "مرحبا"}]}).tobytes()
    assert render({"paper": "58 MM", "direction": "RTL", "lines": [{"text": "مرحبا"}]}).tobytes() == plain
    assert render({"paper": "384", "lines": [{"text": "مرحبا"}]}).tobytes() == plain


def test_logo_width_50_without_unit_is_still_refused():
    # 50 dots or 50%? The caller must say; a guess would print the wrong size.
    with pytest.raises(TemplateError, match="width"):
        render({"lines": [{"logo": LOGO, "width": "50"}]})


# ---- limits -----------------------------------------------------------------------------------

def test_smallest_and_largest_allowed_scale_work():
    r = Receipt(paper="58mm")  # font 22 dots, printable 368 dots
    r.text("x", scale=MIN_FONT_DOTS / 22).text("x", scale=(368 / 2) / 22)
    assert r.image().width == 384


def test_a_receipt_too_long_is_refused_before_memory_is_taken():
    r = Receipt(paper="80mm")
    step = r.max_length // 2 + 10
    r.space(step).space(step)  # each one is fine, together they are not
    with pytest.raises(ValueError, match="the receipt would be .* m of paper"):
        r.image()
    assert r.max_length == MAX_PIXELS // 576


def test_a_very_tall_logo_is_refused_before_it_is_resized():
    tall = Image.new("L", (10, 20000), 0)  # at 552 dots (80 mm minus margins) it would be 1.1 million dots long
    start = time.perf_counter()
    with pytest.raises(ValueError, match="this logo would be 1,104,000 dots long at 552 dots wide"):
        Receipt(paper="80mm").logo(tall, width="100%")
    assert time.perf_counter() - start < 1  # 10 s and gigabytes of memory before the check moved



def test_python_api_raises_valueerror_for_every_bad_argument():
    for call in (
        lambda: Receipt(line_spacing=None),
        lambda: Receipt(font_size="big"),
        lambda: Receipt().text("x", bold=1),
        lambda: Receipt().text(None),
        lambda: Receipt().row("a", "b", widths=5),
        lambda: Receipt().space(1.5),
        lambda: Receipt().qr("x", size=True),
        lambda: Receipt().divider(None),
    ):
        with pytest.raises(ValueError):
            call()


# ---- files: a template from someone else must not open files on this computer ----------------

def test_allow_files_false_refuses_paths_even_ones_that_exist(tmp_path):
    real = tmp_path / "secret.png"
    Image.new("L", (20, 20), 0).save(real)
    for path in (str(real), "secret.png", "../secret.png"):
        with pytest.raises(TemplateError, match="files are not allowed here"):
            from_dict({"lines": [{"logo": path}]}, base_dir=tmp_path, allow_files=False)
    assert from_dict({"lines": [{"logo": LOGO}]}, allow_files=False).image().height > 20


def test_load_passes_allow_files(tmp_path):
    Image.new("L", (20, 20), 0).save(tmp_path / "l.png")
    t = tmp_path / "r.json"
    t.write_text(json.dumps({"lines": [{"logo": "l.png"}]}), encoding="utf-8")
    assert load(t).image().height > 20
    with pytest.raises(TemplateError, match="files are not allowed"):
        load(t, allow_files=False)


def test_a_template_that_is_not_utf8_says_so(tmp_path):
    t = tmp_path / "r.json"
    t.write_bytes('{"lines": [{"text": "مرحبا"}]}'.encode("cp1256"))
    with pytest.raises(TemplateError, match="not UTF-8"):
        load(t)


# ---- the riyal sign (a lesson from a real POS app: it shipped U+20C0, the som sign) ----------

def test_som_sign_warns_and_riyal_sign_does_not():
    with pytest.warns(LookalikeWarning, match="U\\+20C1"):
        Receipt().total("Total", "10 \u20c0")
    with warnings.catch_warnings():
        warnings.simplefilter("error", LookalikeWarning)
        Receipt().total("Total", "10 \u20c1").text("ok \u20c1")


# ---- no junk value may crash: only TemplateError or a valid receipt --------------------------

JUNK = [None, True, False, -1, 0, 0.5, 1e9, float("nan"), "x", "", "1e400", [], {}, ["a"]]
BASE = {
    "title": {"title": "t"},
    "text": {"text": "t"},
    "row": {"row": ["a", "b", "c"]},
    "total": {"total": ["a", "b"]},
    "divider": {"divider": "solid"},
    "space": {"space": 5},
    "logo": {"logo": LOGO},
    "qr": {"qr": "q"},
    "zatca_qr": {"zatca_qr": dict(ZATCA)},
}
OPTIONS = {
    "title": ["scale"], "text": ["align", "bold", "scale"], "row": ["bold", "scale", "widths"],
    "logo": ["width", "align", "dither", "invert"], "qr": ["align", "size", "error"], "zatca_qr": ["align", "size", "error"],
}
TOP = ["paper", "direction", "font_size", "margin", "line_spacing", "threshold"]


def _no_crash(data):
    try:
        img = from_dict(data).image()
    except TemplateError:
        return
    assert img.mode == "1" and img.height < MAX_PIXELS // img.width + 1


@pytest.mark.parametrize("junk", JUNK, ids=repr)
def test_junk_anywhere_never_crashes(junk):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for kind, line in BASE.items():
            _no_crash({"lines": [{kind: junk}]})
            for opt in OPTIONS.get(kind, []):
                _no_crash({"lines": [{**line, opt: junk}]})
        for key in TOP:
            _no_crash({key: junk, "lines": [{"text": "x"}]})
        _no_crash({"lines": [junk]})
        _no_crash({"lines": junk})
        _no_crash(junk)


def test_nan_is_never_a_number():
    with pytest.raises(ValueError, match="real number"):
        Receipt().text("x", scale=math.nan)
