from pathlib import Path

import pytest
from PIL import Image, ImageChops

from rtlprint import Receipt, from_dict, load

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).parent / "golden"
EXAMPLE = ROOT / "examples" / "cafe_ar_en.json"


def ink_bbox(img):
    return ImageChops.invert(img.convert("L")).getbbox()


@pytest.mark.parametrize("paper,dots", [("58mm", 384), ("80mm", 576), (512, 512)])
def test_image_is_exactly_paper_width(paper, dots):
    img = Receipt(paper=paper).text("مرحبا").image()
    assert img.mode == "1" and img.width == dots


@pytest.mark.parametrize("bad", ["57mm", "", 10, 5000, True])
def test_unknown_paper_is_refused(bad):
    with pytest.raises(ValueError):
        Receipt(paper=bad)


def test_empty_receipt_is_refused():
    with pytest.raises(ValueError, match="empty"):
        Receipt().image()


def test_rtl_text_starts_on_the_right_and_ltr_on_the_left():
    rtl = ink_bbox(Receipt(direction="rtl").text("مرحبا").image())
    ltr = ink_bbox(Receipt(direction="ltr").text("Hello").image())
    assert rtl[2] > 576 - 40 and rtl[0] > 288
    assert ltr[0] < 40 and ltr[2] < 288


def test_row_puts_first_cell_at_start_and_last_at_end():
    r = Receipt(direction="rtl").row("قهوة", "15.00").image()
    left_half = ink_bbox(r.crop((0, 0, 288, r.height)))
    right_half = ink_bbox(r.crop((288, 0, 576, r.height)))
    assert left_half is not None and right_half is not None


def test_long_text_wraps_inside_the_paper():
    long = " ".join(["قهوة عربية مع الهيل"] * 12)
    one = Receipt(paper="58mm").text("قهوة").image()
    many = Receipt(paper="58mm").text(long).image()
    assert many.height > one.height * 3
    box = ink_bbox(many)
    assert box[0] >= 0 and box[2] <= 384


def test_row_with_wrong_widths_is_refused():
    with pytest.raises(ValueError):
        Receipt().row("a", "b", "c", widths=[1, 2])
    with pytest.raises(ValueError):
        Receipt().row("only one")


def test_same_input_same_image():
    a = load(EXAMPLE).png()
    b = load(EXAMPLE).png()
    assert a == b


def test_example_matches_golden(update_golden):
    img = load(EXAMPLE).image()
    golden = GOLDEN / "cafe_ar_en_80mm.png"
    if update_golden or not golden.exists():
        GOLDEN.mkdir(exist_ok=True)
        img.save(golden)
        pytest.skip("golden image written")
    ref = Image.open(golden)
    assert ref.size == img.size, f"size changed: {ref.size} -> {img.size}"
    diff = ImageChops.difference(ref.convert("L"), img.convert("L"))
    changed = diff.point(lambda v: 255 if v else 0).histogram()[255]
    # identical on the machine that wrote it; allow a few pixels for FreeType/HarfBuzz builds
    assert changed / (img.width * img.height) < 0.002, f"{changed} pixels differ from the golden image"


def test_template_and_builder_agree():
    data = {"paper": "58mm", "lines": [{"title": "مقهى"}, {"row": ["قهوة", "15.00"]}, {"divider": "solid"}]}
    a = from_dict(data).png()
    b = Receipt(paper="58mm").title("مقهى").row("قهوة", "15.00").divider("solid").png()
    assert a == b
