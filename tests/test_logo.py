import base64
import io
import json

import pytest
from PIL import Image, ImageDraw, ImageOps

from rtlprint import Receipt, TemplateError, from_dict, load
from rtlprint import logo as logomod
from rtlprint.cli import main


def black_shape_on_transparent(size=(120, 80)):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([20, 10, size[0] - 20, size[1] - 10], fill=(0, 0, 0, 255))
    return im


def white_shape_on_transparent(size=(120, 80)):
    im = Image.new("RGBA", size, (255, 255, 255, 0))
    ImageDraw.Draw(im).ellipse([20, 10, size[0] - 20, size[1] - 10], fill=(255, 255, 255, 255))
    return im


def gradient(size=(160, 100)):
    """A smooth left-to-right ramp: needs dots to show its shades."""
    w, h = size
    im = Image.new("L", size)
    im.putdata([int(255 * x / (w - 1)) for _ in range(h) for x in range(w)])
    return im


def flat_three_tones(size=(120, 80)):
    im = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 10, 50, 70], fill=(27, 127, 75))  # a mid-tone green
    d.rectangle([60, 10, 110, 70], fill=(20, 20, 20))
    return im


def ink_share(img):  # 255 = dot prints
    h = img.histogram()
    return h[255] / (img.width * img.height)


# ---- the transparent-background bug and its cousins ----------------------------------------


def test_transparent_background_prints_as_white_paper_not_a_black_box():
    out = logomod.prepare(black_shape_on_transparent(), 120)
    assert out.getpixel((2, 2)) == 0  # a transparent corner: no dot
    assert out.getpixel((60, 40)) == 255  # inside the shape: a dot
    assert 0.3 < ink_share(out) < 0.7


def test_a_white_logo_on_transparent_prints_its_shape():
    out = logomod.prepare(white_shape_on_transparent(), 120)
    assert out.getpixel((2, 2)) == 0 and out.getpixel((60, 40)) == 255


def test_a_logo_that_would_print_blank_is_refused_with_a_hint():
    with pytest.raises(ValueError, match="blank paper.*invert=True"):
        logomod.prepare(Image.new("RGB", (50, 50), "white"), 50)
    with pytest.raises(ValueError, match="blank paper"):
        Receipt().logo(Image.new("RGB", (50, 50), "white"))  # fails at the call, not at print time


def test_invert_swaps_black_and_white():
    plain = logomod.prepare(black_shape_on_transparent(), 120)
    inv = logomod.prepare(black_shape_on_transparent(), 120, invert=True)
    assert ImageOps.invert(plain).tobytes() == inv.tobytes()


def test_a_pale_logo_still_prints_dark():
    pale = Image.new("RGB", (100, 60), (255, 255, 255))
    ImageDraw.Draw(pale).rectangle([20, 10, 80, 50], fill=(215, 215, 215))
    assert ink_share(logomod.prepare(pale, 100)) > 0.2  # contrast is stretched; it does not vanish


# ---- size ------------------------------------------------------------------------------------


def dots_wide(img):
    xs = [x for x in range(img.width) for y in range(img.height) if img.getpixel((x, y)) == 0]
    return min(xs), max(xs)


def test_default_width_is_half_of_the_printable_width():
    r = Receipt(paper="80mm")
    assert r._logo_width(None) == round((576 - 2 * r.margin) / 2)


@pytest.mark.parametrize("width", [200, 200.0, "50%", "100%", " 25% "])
def test_width_in_dots_or_percent(width):
    r = Receipt(paper="80mm")
    cw = 576 - 2 * r.margin  # the printable width
    expected = {200: 200, 200.0: 200, "50%": round(cw * 0.5), "100%": cw, " 25% ": round(cw * 0.25)}[width]
    assert r._logo_width(width) == expected


@pytest.mark.parametrize("bad", [7, 5000, 12.5, True, "0%", "101%", "wide", "50", "", [100]])
def test_bad_widths_are_refused_with_a_clear_message(bad):
    with pytest.raises(ValueError, match="width"):
        Receipt(paper="80mm")._logo_width(bad)


def test_one_picture_pixel_is_one_printer_dot_nothing_is_stretched_later():
    r = Receipt(paper="80mm").logo(gradient(), width=300, dither="floyd")
    out = logomod.prepare(gradient(), 300, dither="floyd")
    img = r.image()
    left = r._x(0, r._content_width, 300, "center")
    top = round(r.font_size * 0.4) + r.margin
    crop = img.crop((round(left), top, round(left) + 300, top + out.height)).convert("L")
    assert ImageOps.invert(crop).tobytes() == out.tobytes()  # the receipt holds the very same dots


def test_the_logo_keeps_its_shape_proportions():
    out = logomod.prepare(black_shape_on_transparent((200, 100)), 100)
    assert out.size == (100, 50)


# ---- alignment ---------------------------------------------------------------------------------


def test_alignment_follows_the_receipt_direction():
    def edges(direction, align):
        img = Receipt(paper="80mm", direction=direction).logo(black_shape_on_transparent((200, 100)), width=200, align=align).image()
        return dots_wide(img)

    margin = Receipt(paper="80mm").margin
    assert edges("ltr", "start")[0] >= margin and edges("ltr", "start")[0] < margin + 60  # the shape starts inside its box at the left
    lo, hi = edges("rtl", "start")
    assert hi > 576 - margin - 60  # start of a right-to-left receipt: the right side
    lo, hi = edges("ltr", "center")
    assert abs((lo + hi) / 2 - 287.5) <= 2


def test_bad_align_is_refused():
    with pytest.raises(ValueError, match="align"):
        Receipt().logo(black_shape_on_transparent(), align="left")


# ---- dithering ---------------------------------------------------------------------------------


def test_auto_prints_flat_artwork_as_plain_black_and_white():
    img = flat_three_tones()
    auto = logomod.prepare(img, 120)
    assert auto.tobytes() == logomod.prepare(img, 120, dither="none").tobytes()
    assert ink_share(auto) > 0.3  # the mid-tone green became solid, not a dotted screen


def test_auto_shades_a_photo_like_picture_with_dots():
    auto = logomod.prepare(gradient(), 160)
    assert auto.tobytes() == logomod.prepare(gradient(), 160, dither="atkinson").tobytes()
    assert auto.tobytes() != logomod.prepare(gradient(), 160, dither="none").tobytes()
    columns = [sum(1 for y in range(auto.height) if auto.getpixel((x, y))) for x in range(0, 160, 20)]
    assert columns[0] > columns[-1]  # the ramp is dark on the left: more dots there than on the right


@pytest.mark.parametrize("mode, tolerance", [("floyd", 0.04), ("atkinson", 0.12)])
def test_dithering_keeps_the_overall_darkness(mode, tolerance):
    mid = Image.new("L", (200, 120), 150)  # a flat mid-grey: a good mean test for any dither
    mid.putpixel((0, 0), 0)
    mid.putpixel((1, 0), 255)  # not one flat tone, so the picture is not treated as "flat" below
    out = logomod.prepare(mid, 200, dither=mode)
    expected_ink = 1 - 150 / 255
    assert abs(ink_share(out) - expected_ink) < tolerance


def reference_atkinson(img):
    """A second, differently written Atkinson (offsets on a 2D grid), to check the real one against."""
    w, h = img.size
    grid = [[float(img.getpixel((x, y))) for x in range(w)] for y in range(h)]
    for y in range(h):
        for x in range(w):
            old = grid[y][x]
            new = 255.0 if old >= 128 else 0.0
            grid[y][x] = new
            for dx, dy in ((1, 0), (2, 0), (-1, 1), (0, 1), (1, 1), (0, 2)):
                if 0 <= x + dx < w and 0 <= y + dy < h:
                    grid[y + dy][x + dx] += (old - new) / 8
    out = Image.new("L", (w, h))
    out.putdata([255 if grid[y][x] >= 128 else 0 for y in range(h) for x in range(w)])
    return out


def test_atkinson_matches_an_independent_implementation():
    src = gradient((60, 24))
    assert logomod._atkinson(src).tobytes() == reference_atkinson(src).tobytes()


def test_shrinking_averages_fine_detail_instead_of_dropping_it():
    stripes = Image.new("L", (200, 40), 255)
    for x in range(0, 200, 2):
        ImageDraw.Draw(stripes).line([(x, 0), (x, 39)], fill=0)  # 1-pixel black and white lines
    share = ink_share(logomod.prepare(stripes, 100, dither="floyd"))
    assert 0.35 < share < 0.65  # about half grey: neither all black nor all white


def test_the_three_modes_give_black_and_white_only():
    for mode in ("none", "floyd", "atkinson"):
        out = logomod.prepare(gradient(), 160, dither=mode)
        assert set(out.tobytes()) <= {0, 255}


def test_unknown_dither_is_refused():
    with pytest.raises(ValueError, match="dither must be one of"):
        Receipt().logo(black_shape_on_transparent(), dither="fancy")


def test_same_input_same_dots():
    a = logomod.prepare(gradient(), 160, dither="atkinson").tobytes()
    assert a == logomod.prepare(gradient(), 160, dither="atkinson").tobytes()


# ---- where the logo can come from ----------------------------------------------------------------


@pytest.fixture
def png_file(tmp_path):
    p = tmp_path / "logo.png"
    black_shape_on_transparent().save(p)
    return p


def test_every_kind_of_source_gives_the_same_dots(png_file):
    raw = png_file.read_bytes()
    data_uri = "data:image/png;base64," + base64.b64encode(raw).decode()
    want = logomod.prepare(black_shape_on_transparent(), 120).tobytes()
    for source in (str(png_file), png_file, raw, bytearray(raw), io.BytesIO(raw), data_uri, black_shape_on_transparent()):
        assert logomod.prepare(source, 120).tobytes() == want


def test_a_receipt_accepts_a_path_directly(png_file):
    assert Receipt().logo(png_file).image().height > 20


@pytest.mark.parametrize(
    "source, message",
    [
        ("no/such/file.png", "logo file not found"),
        (b"this is not an image", "cannot read the logo as an image"),
        ("data:image/png;base64,@@@@", "cannot read the logo"),
        ("data:image/png,rawtext", "must look like"),
        (12345, "file path, a PIL image"),
    ],
)
def test_unusable_sources_are_refused_with_a_clear_message(source, message):
    with pytest.raises(ValueError, match=message):
        logomod.prepare(source, 100)


def test_a_text_file_and_an_svg_are_not_images(tmp_path):
    txt = tmp_path / "logo.png"
    txt.write_text("hello")
    with pytest.raises(ValueError, match="cannot read"):
        logomod.prepare(txt, 100)
    svg = tmp_path / "logo.svg"
    svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    with pytest.raises(ValueError, match="SVG is not supported"):
        logomod.prepare(svg, 100)


def test_a_huge_picture_is_refused_instead_of_eating_memory():
    with pytest.raises(ValueError, match="too big"):
        logomod.prepare(Image.new("1", (8000, 6000)), 100)


def test_the_source_image_is_not_changed():
    src = black_shape_on_transparent()
    before = src.tobytes()
    logomod.prepare(src, 100)
    assert src.tobytes() == before


def test_palette_png_with_transparency(tmp_path):
    p = tmp_path / "pal.png"
    im = Image.new("P", (40, 40), 0)
    im.putpalette([255, 255, 255, 0, 0, 0] + [0] * 250 * 3)
    ImageDraw.Draw(im).rectangle([10, 10, 30, 30], fill=1)
    im.info["transparency"] = 0
    im.save(p, transparency=0)
    out = logomod.prepare(p, 40)
    assert out.getpixel((1, 1)) == 0 and out.getpixel((20, 20)) == 255


# ---- JSON templates and the command line ------------------------------------------------------------


def test_template_logo_path_is_relative_to_the_template_file(tmp_path, monkeypatch):
    sub = tmp_path / "shop"
    sub.mkdir()
    black_shape_on_transparent().save(sub / "logo.png")
    (sub / "r.json").write_text(json.dumps({"lines": [{"logo": "logo.png", "width": "40%"}, {"title": "x"}]}), encoding="utf-8")
    monkeypatch.chdir(tmp_path)  # somewhere else: the path must still be found
    assert load(sub / "r.json").image().height > 60


def test_template_logo_from_base_dir_and_from_data_uri(tmp_path):
    black_shape_on_transparent().save(tmp_path / "l.png")
    data = {"lines": [{"logo": "l.png"}]}
    assert from_dict(data, base_dir=tmp_path).image().height > 40
    raw = (tmp_path / "l.png").read_bytes()
    uri = "data:image/png;base64," + base64.b64encode(raw).decode()
    assert from_dict({"lines": [{"logo": uri}]}).image().height > 40  # no file at all: good for n8n and AI agents


@pytest.mark.parametrize(
    "line, message",
    [
        ({"logo": 5}, r"lines\[0\].logo must be a file path"),
        ({"logo": ""}, r"lines\[0\].logo must be a file path"),
        ({"logo": "missing.png"}, r"lines\[0\]: logo file not found"),
        ({"logo": "x", "colour": 1}, "unknown options"),
    ],
)
def test_template_logo_errors_name_the_line(line, message):
    with pytest.raises(TemplateError, match=message):
        from_dict({"lines": [line]})


def test_cli_renders_a_template_with_a_logo(tmp_path):
    black_shape_on_transparent().save(tmp_path / "l.png")
    (tmp_path / "r.json").write_text(json.dumps({"paper": "58mm", "lines": [{"logo": "l.png"}, {"title": "hi"}]}), encoding="utf-8")
    out = tmp_path / "out.png"
    assert main(["render", str(tmp_path / "r.json"), "-o", str(out)]) == 0
    assert Image.open(out).width == 384


def test_escpos_bytes_carry_the_logo(png_file):
    with_logo = Receipt(paper="58mm").logo(png_file).escpos()
    without = Receipt(paper="58mm").title("x").escpos()
    assert len(with_logo) > len(without) and with_logo.startswith(b"\x1b@")
