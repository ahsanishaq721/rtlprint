import base64
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from rtlprint import zatca
from rtlprint.zatca import ZatcaError, decode, encode


def tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag, len(value)]) + value


def test_matches_the_zatca_community_sample():
    # "Bobs Basement Records" sample from the ZATCA community page: tags 1 to 5, lengths 0x15 0x0F 0x14 0x0A 0x09.
    # The expected bytes are written out by hand here, not produced by the library.
    expected = (
        b"\x01\x15Bobs Basement Records"
        b"\x02\x0f100025906700003"
        b"\x03\x142022-04-25T15:30:00Z"
        b"\x04\x0a2100100.99"
        b"\x05\x09315015.15"
    )
    text = encode("Bobs Basement Records", "100025906700003", "2022-04-25T15:30:00Z", "2100100.99", "315015.15")
    assert base64.b64decode(text) == expected
    assert len(expected) == 85 and len(text) == 116 and text.endswith("==")  # sizes the page's hex implies


def test_length_counts_bytes_not_characters():
    name = "مقهى النخلة"  # 11 characters, 21 bytes in UTF-8
    raw = base64.b64decode(encode(name, "300123456700003", "2026-12-05T10:30:00Z", "48.50", "6.33"))
    assert len(name) == 11 and raw[0] == 1 and raw[1] == 21
    assert raw[2:23].decode("utf-8") == name


def test_round_trip_with_phase_2_tags():
    h, sig, key, ca = bytes(range(32)), b"\x30" * 71, b"\x04" * 88, b"\x99" * 70
    text = encode("Palm Cafe", "300123456700003", "2026-12-05T10:30:00Z", 48.5, Decimal("6.33"),
                  invoice_hash=h, signature=sig, public_key=key, ca_signature=ca)
    got = decode(text)
    assert list(got) == ["seller", "vat_number", "timestamp", "total", "vat",
                         "invoice_hash", "signature", "public_key", "ca_signature"]
    assert got["total"] == "48.50" and got["vat"] == "6.33"
    assert got["invoice_hash"] == h and got["signature"] == sig and got["public_key"] == key and got["ca_signature"] == ca


def test_text_signature_goes_in_as_utf8():
    text = encode("A", "300123456700003", "2026-12-05T10:30:00Z", "1", "0.15",
                  invoice_hash="QnVEexW4nWv4CaE39a/66Jp/OXO/evHQ8pDlG7weq/4=", signature="MEUCIQ", public_key="MFYw")
    assert decode(text)["signature"] == b"MEUCIQ"


def test_aware_datetime_is_written_in_utc():
    ksa = timezone(timedelta(hours=3))
    t = datetime(2026, 12, 5, 13, 30, 0, tzinfo=ksa)
    assert decode(encode("A", "300123456700003", t, "1", "0"))["timestamp"] == "2026-12-05T10:30:00Z"


def test_amounts_are_normalised():
    cases = {"48.5": "48.50", 48: "48.00", "٤٨٫٥٠": "48.50", "  7 ": "7.00", Decimal("1250.5"): "1250.50", "0": "0.00"}
    for given, want in cases.items():
        assert decode(encode("A", "300123456700003", "2026-12-05T10:30:00Z", given, "0"))["total"] == want


def test_arabic_digits_in_the_vat_number():
    assert decode(encode("A", "٣٠٠١٢٣٤٥٦٧٠٠٠٠٣", "2026-12-05T10:30:00Z", "1", "0"))["vat_number"] == "300123456700003"


GOOD = dict(seller="A", vat_number="300123456700003", timestamp="2026-12-05T10:30:00Z", total="1", vat="0")


@pytest.mark.parametrize(
    "change, message",
    [
        ({"seller": ""}, "seller"),
        ({"seller": "x" * 256}, "256 bytes"),
        ({"seller": "ب" * 128}, "256 bytes"),  # 128 characters but 256 bytes
        ({"vat_number": "123"}, "15 digits"),
        ({"vat_number": "30012345670000X"}, "15 digits"),
        ({"timestamp": datetime(2026, 12, 5, 10, 30)}, "without a time zone"),
        ({"timestamp": "5 Dec 2026"}, "ISO 8601"),
        ({"total": "1,250.50"}, "thousands"),
        ({"total": "abc"}, "not a number"),
        ({"total": 0.1 + 0.2}, "more than 2 decimal"),
        ({"total": "48.505"}, "more than 2 decimal"),
        ({"total": float("nan")}, "finite"),
        ({"vat": None}, "number or text"),
        ({"total": True}, "number or text"),
        ({"signature": b"x"}, "go together"),
        ({"invoice_hash": b"x" * 32, "signature": b"x"}, "public_key"),
        ({"invoice_hash": b"x" * 32, "signature": b"x" * 71, "public_key": b"x" * 300}, "300 bytes"),
        ({"invoice_hash": b"x" * 200, "signature": b"x" * 200, "public_key": b"x" * 200}, "at most 700"),
    ],
)
def test_bad_values_are_refused_with_a_clear_message(change, message):
    with pytest.raises(ZatcaError, match=message):
        encode(**{**GOOD, **change})


def test_strict_false_skips_only_the_vat_number_check():
    assert decode(encode(**{**GOOD, "vat_number": "123"}, strict=False))["vat_number"] == "123"
    with pytest.raises(ZatcaError):
        encode(**{**GOOD, "total": "1.234"}, strict=False)


def test_three_decimals_when_asked():
    assert decode(encode(**{**GOOD, "total": "1.234"}, decimals=3))["total"] == "1.234"


@pytest.mark.parametrize(
    "payload, message",
    [
        ("not base64!!", "Base64"),
        (base64.b64encode(b"\x01").decode(), "stops inside"),
        (base64.b64encode(b"\x01\x05ab").decode(), "only 2 are left"),
        (base64.b64encode(tlv(1, b"a") + tlv(1, b"b")).decode(), "twice"),
        (base64.b64encode(tlv(1, b"\xff\xfe")).decode(), "UTF-8"),
        ("", "empty"),
    ],
)
def test_decode_refuses_broken_text(payload, message):
    with pytest.raises(ZatcaError, match=message):
        decode(payload)


def test_unknown_tag_comes_back_as_bytes():
    assert decode(base64.b64encode(tlv(1, b"a") + tlv(12, b"zz")).decode()) == {"seller": "a", "tag_12": b"zz"}


def test_module_is_reachable_from_the_package():
    import rtlprint

    assert rtlprint.zatca is zatca
