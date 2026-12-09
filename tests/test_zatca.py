import base64
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from rtlprint import zatca
from rtlprint.zatca import ZatcaError, decode, encode


def tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag, len(value)]) + value


# A QR built with zatca.encode for a made-up simplified invoice (VAT 399999999900003, issued
# 14:20 Riyadh time), signed with a test certificate from ZATCA's Integration Sandbox. On 9 Dec 2026
# the sandbox's compliance check answered REPORTED / PASS for it. Tags 6 to 9: the invoice hash as
# Base64 text, the XML SignatureValue as Base64 text, the certificate's public key (DER) and the
# certificate's signature (DER). The sandbox refused tag 7 as raw bytes, and refused the layout of
# ZATCA's older SDK 3.0.8 (public key in tag 7).
SANDBOX_QR = (
    "ARXYqtmF2LEg2KfZhNmF2K/ZitmG2KkCDzM5OTk5OTk5OTkwMDAwMwMUMjAyNi0xMi0wOVQxMToyMDowMFoEBjI1Ni40NQUFMzMu"
    "NDUGLDdnWW8xRHk3QWlnRkxRd3VROGlGTGVxR0dpYVVtWFoybncydjZYd2M0dmM9B2BNRVVDSVFEaFg1ekFUOVFmMVRzSE5wREVT"
    "aVRIK0QwbmtZbDVyU3g5NyttNHFZRldnQUlnYmhaaVFVbFdxNGhMNTZza281NlRpSE95WkMvd1hXdXBMcEt4ZTRDS3J4TT0IWDBW"
    "MBAGByqGSM49AgEGBSuBBAAKA0IABLBl4QB4WB8S4Y/BcZY4U4u9504V7G+Y+q839VcKTu8UFUozgQxVmMvAVwR9kfqrkyRVe8JN"
    "t9+zC7GukEQOj78JRjBEAiA9ZcohjC8Hka7QAUQAtWzQfCIhdcLSTqjMoKwcMCtqWgIgdaiFWKzTSzvrW8Kb0gnZ2OYT5YMY93k4"
    "C9vfvhAMITs="
)


def test_rebuilds_a_qr_that_zatcas_sandbox_passed_byte_for_byte():
    fields = decode(SANDBOX_QR)
    assert fields["vat_number"] == "399999999900003"
    assert fields["timestamp"] == "2026-12-09T11:20:00Z"  # 14:20 in Riyadh (UTC+3), in UTC
    assert (fields["total"], fields["vat"]) == ("256.45", "33.45")
    signature = base64.b64decode(fields["signature"], validate=True)  # tag 7 is Base64 text...
    assert signature[0] == 0x30  # ...of a DER ECDSA signature
    assert fields["public_key"][:2] == b"0V"  # tag 8: a DER SubjectPublicKeyInfo, 88 bytes for secp256k1
    assert len(fields["public_key"]) == 88
    assert fields["ca_signature"][0] == 0x30  # tag 9: the certificate's DER signature
    again = encode(fields["seller"], fields["vat_number"],
                   datetime(2026, 12, 9, 14, 20, tzinfo=timezone(timedelta(hours=3))),
                   fields["total"], fields["vat"],
                   invoice_hash=fields["invoice_hash"], signature=fields["signature"],
                   public_key=fields["public_key"], ca_signature=fields["ca_signature"])
    assert again == SANDBOX_QR


# The QR that ZATCA's newest SDK (3.4.9, `-sign`) wrote for the same made-up invoice, with the SDK's
# bundled test certificate, on 9 Dec 2026. The same SDK's QR check passed it. It shows the layout
# ZATCA's own code uses: the same as SANDBOX_QR, and the time as the invoice's date and time with
# no zone.
SDK_349_QR = (
    "ARXYqtmF2LEg2KfZhNmF2K/ZitmG2KkCDzM5OTk5OTk5OTkwMDAwMwMTMjAyNi0xMi0wOVQxNDoyMDowMAQGMjU2LjQ1BQUzMy40"
    "NQYsN2dZbzFEeTdBaWdGTFF3dVE4aUZMZXFHR2lhVW1YWjJudzJ2Nlh3YzR2Yz0HYE1FVUNJQk1Sdncva2JqR1liWUpXOW16M1RR"
    "azJ1Y09RYWUzNjFhTlZhbUpVeGtBZ0FpRUE0YU5pYVFtWjlCcDBuVXM5Rys1MzNHTFVZamdiUXJwc1hsSkYwTDlaa0dzPQhYMFYw"
    "EAYHKoZIzj0CAQYFK4EEAAoDQgAE/74h9p2lVXacgWURX6vL3SuW//Xn/wv2iFbOw73wX10aZuiabfE0qpMCIht2JAX1DQ9RQ2vj"
    "65mFKpg7L50f1QlIMEYCIQCOFnJTjtvT1BtdL0GTcf6m46Pxrd1lHj9AnbNUKoFf/gIhAOf/4OkGlW2ujtGtiqKfDBMtxFag8f41"
    "Wt0DvdRdAHqu"
)


def test_rebuilds_the_qr_of_zatcas_newest_sdk_byte_for_byte():
    fields = decode(SDK_349_QR)
    assert fields["timestamp"] == "2026-12-09T14:20:00"  # the invoice's IssueDate T IssueTime, no zone
    base64.b64decode(fields["signature"], validate=True)  # tag 7: Base64 text, as in SANDBOX_QR
    assert len(fields["public_key"]) == 88  # tag 8: DER public key, as in SANDBOX_QR
    again = encode(fields["seller"], fields["vat_number"], "2026-12-09T14:20:00", fields["total"], fields["vat"],
                   invoice_hash=fields["invoice_hash"], signature=fields["signature"],
                   public_key=fields["public_key"], ca_signature=fields["ca_signature"])
    assert again == SDK_349_QR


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


# ---- a standard (B2B) invoice's QR ----------------------------------------------------------------

def test_a_standard_invoice_qr_has_tags_1_to_8_and_is_drawn_exactly_as_given():
    """ZATCA makes the QR of a standard (B2B) invoice itself, during clearance, and the taxpayer only
    draws the text it gets back (Detailed Guidelines, FAQ: "Taxpayers are expected just to visualize
    the QR Code"). The QR has tags 1 to 8; tag 9 is only for simplified invoices (Detailed Technical
    Guideline, section 6). ZATCA's own SDK 3.4.9 samples agree (all 20 sample invoices read on 9 Dec
    2026): the standard ones (type code 01) have tags 1 to 8 and 456 to 536 characters, the simplified
    ones (type code 02) tags 1 to 9 and 628 to 632 characters. This is a
    made-up one of the same shape, built from the sandbox QR above without its tag 9."""
    zxingcpp = pytest.importorskip("zxingcpp")
    from rtlprint import Receipt

    full = decode(SANDBOX_QR)
    standard = encode("Al Waha", "399999999900003", "2026-12-09T19:05:00", "93.50", "12.20",
                      invoice_hash=full["invoice_hash"], signature=full["signature"], public_key=full["public_key"])
    fields = decode(standard)
    assert list(fields) == ["seller", "vat_number", "timestamp", "total", "vat", "invoice_hash", "signature", "public_key"]
    assert "ca_signature" not in fields and fields["total"] == "93.50"
    for paper in ("58mm", "80mm"):
        receipt = Receipt(paper=paper).title("x").qr(standard)         # drawn as given, nothing rebuilt
        assert receipt.check().ok
        found = [r.text for r in zxingcpp.read_barcodes(receipt.image().convert("L"))
                 if r.format == zxingcpp.BarcodeFormat.QRCode]
        assert found == [standard]
