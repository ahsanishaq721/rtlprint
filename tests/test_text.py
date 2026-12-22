import warnings

import pytest

from rtlprint.text import MissingGlyphWarning, Style, _shape, bundled, measure, shape_line, wrap

AR = bundled("NotoNaskhArabic-Regular")
LAT = bundled("NotoSans-Regular")
STYLE = Style(AR, LAT, 26)


def gids(text, rtl=True):
    infos, _ = _shape(AR, text, rtl)
    return [i.codepoint for i in infos]


def test_letters_join():
    # the joined word must not be the isolated letters side by side
    isolated = [gids(ch)[0] for ch in "سلام"]
    assert sorted(gids("سلام")) != sorted(isolated)


def test_lam_takes_its_joining_form_before_alef():
    assert gids("لا")[-1] != gids("ل")[0]  # glyphs come out in visual order, lam is last


@pytest.mark.parametrize("ch", ["⃁", "ٹ", "ڈ", "ڑ", "ں", "ھ", "ہ", "ے", "٠", "۰"])
def test_bundled_arabic_font_covers(ch):
    # new riyal sign, Urdu/Persian letters, Arabic-Indic and Persian digits
    assert AR.has(ch)


def test_missing_character_warns_and_is_left_out():
    with pytest.warns(MissingGlyphWarning):
        line = shape_line("abc 中", STYLE, False)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        ref = shape_line("abc ", STYLE, False)
    assert len(line.glyphs) == len(ref.glyphs)


def test_mixed_line_uses_both_fonts():
    line = shape_line("Total / الإجمالي", STYLE, True)
    assert {g.font for g in line.glyphs} == {AR, LAT}


def test_english_and_price_sit_left_of_arabic_in_rtl_line():
    line = shape_line("قهوة عربية / Arabic coffee 30.00", STYLE, True)
    # "Arabic coffee 30.00" comes first from the left (18 glyphs: "ff" is one ligature),
    # Arabic last; the slash is drawn by the Latin font because Noto Naskh Arabic has none
    assert all(g.font is LAT for g in line.glyphs[:18])
    assert line.glyphs[-1].font is AR
    assert not AR.has("/")


def test_wrap_breaks_long_latin_word_across_lines():
    word = "A" * 120
    max_width = 350.0
    lines = wrap(word, STYLE, False, max_width)
    assert len(lines) > 1
    assert "".join(lines) == word
    assert all(measure(line, STYLE, False) <= max_width for line in lines)


def test_wrap_breaks_long_url_without_dropping_surrounding_words():
    url = "https://example.com/receipts/2026/order-00001234567890-abcdef"
    max_width = 300.0
    lines = wrap(f"Link: {url} ok", STYLE, False, max_width)
    assert lines[0] == "Link:"
    assert all(measure(line, STYLE, False) <= max_width for line in lines)
    assert "".join(lines[1:]).replace(" ", "") == f"{url}ok"


def test_wrap_keeps_combining_marks_attached_when_breaking_word():
    word = "e\u0301" * 50
    max_width = 200.0
    lines = wrap(word, STYLE, False, max_width)
    assert len(lines) > 1
    assert "".join(lines) == word
    assert all(not line.startswith("\u0301") for line in lines)
    assert all(measure(line, STYLE, False) <= max_width for line in lines)


def test_wrap_refuses_to_break_oversized_arabic_word():
    long_arabic = "م" * 80
    with pytest.raises(ValueError, match="Arabic word"):
        wrap(long_arabic, STYLE, True, 200.0)
