import json

import pytest
from PIL import Image

from rtlprint import Receipt, TemplateError, from_dict
from rtlprint.cli import main
from rtlprint.escpos import job, raster


def test_raster_header_and_size():
    img = Image.new("1", (576, 10), 1)
    data = raster(img)
    assert data[:4] == b"\x1dv0\x00"
    assert data[4:8] == bytes([72, 0, 10, 0])  # 576 / 8 = 72 bytes a row, 10 rows
    assert len(data) == 8 + 72 * 10


def test_black_pixel_prints_white_does_not():
    img = Image.new("1", (8, 1), 1)  # white
    img.putpixel((0, 0), 0)  # one black dot, far left
    assert raster(img)[8:] == b"\x80"


def test_width_is_padded_to_whole_bytes():
    data = raster(Image.new("1", (10, 1), 1))
    assert data[4] == 2 and len(data) == 8 + 2


def test_tall_image_is_sent_in_bands():
    data = raster(Image.new("1", (8, 600), 1), band_height=256)
    assert data.count(b"\x1dv0\x00") == 3


def test_job_starts_with_reset_and_ends_with_cut():
    data = job(Image.new("1", (8, 1), 1))
    assert data.startswith(b"\x1b@") and data.endswith(b"\x1dVB\x00")
    assert not job(Image.new("1", (8, 1), 1), cut=False).endswith(b"\x1dVB\x00")


def test_receipt_escpos_matches_its_image():
    r = Receipt(paper="58mm").text("مرحبا Hello 12.50")
    img = r.image()
    data = r.escpos()
    assert data[2:6] == b"\x1dv0\x00"
    assert data[6] == 384 // 8
    assert data[8] | data[9] << 8 == min(img.height, 256)


@pytest.mark.parametrize(
    "data,msg",
    [
        ([], "JSON object"),
        ({"lines": []}, "non-empty"),
        ({"paper": "57mm", "lines": [{"text": "x"}]}, "unknown paper"),
        ({"lines": [{"text": "x", "title": "y"}]}, "exactly one"),
        ({"lines": [{"row": ["x"]}]}, "lines\\[0\\]"),
        ({"lines": [{"text": "x", "colour": "red"}]}, "unknown options"),
        ({"lines": [{"total": ["a", "b", "c"]}]}, "label, amount"),
        ({"lines": [{"text": "x", "align": "left"}]}, "align"),
        ({"font": "x", "lines": [{"text": "x"}]}, "unknown top-level"),
    ],
)
def test_bad_templates_say_what_is_wrong(data, msg):
    with pytest.raises(TemplateError, match=msg):
        from_dict(data)


def test_cli_writes_png_and_bytes(tmp_path):
    t = tmp_path / "r.json"
    t.write_text(json.dumps({"lines": [{"title": "مقهى"}, {"total": ["Total", "10.00"]}]}), encoding="utf-8")
    png, bin_ = tmp_path / "r.png", tmp_path / "r.bin"
    assert main(["render", str(t), "-o", str(png), "--escpos", str(bin_)]) == 0
    assert Image.open(png).width == 576
    assert bin_.read_bytes().startswith(b"\x1b@")


def test_cli_bad_input_exits_2(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert main(["render", str(bad), "-o", str(tmp_path / "x.png")]) == 2
    assert "not valid JSON" in capsys.readouterr().err
    assert main(["render", str(tmp_path / "missing.json"), "-o", "x.png"]) == 2
    assert not (tmp_path / "x.png").exists()
