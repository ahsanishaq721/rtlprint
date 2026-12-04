from rtlprint.bidi import first_strong_rtl, visual_runs


def runs(text, rtl):
    return [(r.text, r.level) for r in visual_runs(text, rtl)]


def test_number_inside_arabic_stays_one_ltr_run():
    # logical: "total 1,250.50 riyal"; on paper the number sits between the two words
    text = "المجموع 1,250.50 ريال"
    assert runs(text, True) == [(" ريال", 1), ("1,250.50", 2), ("المجموع ", 1)]


def test_percent_joins_its_number():
    assert ("15%", 2) in runs("ضريبة 15% فقط", True)


def test_riyal_sign_next_to_number_joins_it():
    # U+20C1 is unknown to Python < 3.15's Unicode data; it must still stick to the amount
    assert ("⃁48.50", 2) in runs("الإجمالي ⃁48.50", True)


def test_english_then_arabic_in_rtl_line():
    # the slash and spaces take the line's RTL direction and join the Arabic run
    assert runs("Total / الإجمالي", True) == [(" / الإجمالي", 1), ("Total", 2)]


def test_english_then_arabic_in_ltr_line():
    assert runs("Total / الإجمالي", False) == [("Total / ", 0), ("الإجمالي", 1)]


def test_number_after_latin_is_plain_ltr():
    assert runs("VAT No: 300123456700003", False) == [("VAT No: 300123456700003", 0)]


def test_arabic_indic_digits_are_numbers():
    assert ("١٢٫٥٠", 2) in runs("السعر ١٢٫٥٠", True)


def test_empty_and_neutral_only():
    assert visual_runs("", True) == []
    assert runs("---", True) == [("---", 1)]


def test_first_strong():
    assert first_strong_rtl("123 مرحبا") is True
    assert first_strong_rtl("12 abc") is False
    assert first_strong_rtl("12.50") is None
