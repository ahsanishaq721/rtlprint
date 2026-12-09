"""The QR text of a Saudi (ZATCA) e-invoice: build it, check it, read it back.

This is a helper, not a certification. It packs the fields into the TLV bytes the ZATCA
specification describes and Base64-encodes them. It does not sign anything and it does not
talk to ZATCA: the hash, the signature, the public key and the CA stamp (tags 6 to 9) come from
your own signing step, and you pass them in. Check your result with ZATCA's own validator
before you rely on it.

Source: "Electronic Invoice Security Features Implementation Standards", version 1.2
(19 May 2023), section 4.1. What it says, and what this module does with it:

- Each field is Tag (1 byte), Length (1 byte, an unsigned 8-bit number) and Value.
- Tags 1 to 5 are UTF-8 text. The length counts BYTES, not characters, so an Arabic seller
  name is about twice as long as its character count.
- The TLV bytes are Base64-encoded, and the text may be at most 700 characters.
- Tag 3 is a time stamp "in accordance with ISO 8601" (their example: 2022-02-21T12:13:57Z).
"""

from __future__ import annotations

import base64
import binascii
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Union

__all__ = ["encode", "decode", "ZatcaError"]

Binary = Union[bytes, bytearray, str]

MAX_PAYLOAD_CHARS = 700  # spec section 4.1: "Base64 format with up to 700 characters"
MAX_VALUE_BYTES = 255  # the length field is one byte

TAG_NAMES = {
    1: "seller",
    2: "vat_number",
    3: "timestamp",
    4: "total",
    5: "vat",
    6: "invoice_hash",
    7: "signature",
    8: "public_key",
    9: "ca_signature",
}
_TEXT_TAGS = {1, 2, 3, 4, 5}

# Arabic-Indic and Persian digits, and the Arabic decimal separator, to plain ASCII
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")
_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})?$")


class ZatcaError(ValueError):
    """The values cannot make a valid ZATCA QR text. The message says which one and why."""


def _text(name: str, value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ZatcaError(f"{name} is required and must be non-empty text")
    return value.strip()


def _vat_number(value: object, strict: bool) -> str:
    text = _text("vat_number", str(value) if isinstance(value, int) else value)
    text = text.translate(_DIGITS).replace(" ", "")
    if strict and not re.fullmatch(r"\d{15}", text):
        raise ZatcaError(
            f"vat_number {text!r} is not 15 digits (Saudi VAT registration numbers have 15). "
            "Pass strict=False to skip this check."
        )
    return text


def _timestamp(value: object) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ZatcaError(
                "timestamp is a datetime without a time zone, so the QR could be hours off. "
                "Pass an aware datetime (for example datetime(..., tzinfo=timezone.utc)), or the "
                "invoice's date and time as text with no zone, as on the invoice, like '2026-12-05T13:30:00'."
            )
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = _text("timestamp", value)
    if not _TIMESTAMP.match(text):
        raise ZatcaError(f"timestamp {text!r} is not ISO 8601: write the invoice's date and time like '2026-12-05T13:30:00'")
    return text


def _money(name: str, value: object, decimals: int) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ZatcaError(f"{name} must be a number or text like '48.50'")
    text = str(value).translate(_DIGITS).strip() if not isinstance(value, Decimal) else str(value)
    try:
        number = Decimal(text)
    except InvalidOperation:
        hint = " (no thousands separators: write 1250.50, not 1,250.50)" if "," in text else ""
        raise ZatcaError(f"{name} {value!r} is not a number{hint}") from None
    if not number.is_finite():
        raise ZatcaError(f"{name} {value!r} is not a finite number")
    step = Decimal(1).scaleb(-decimals)
    rounded = number.quantize(step)
    if rounded != number:
        raise ZatcaError(
            f"{name} {value!r} has more than {decimals} decimal places. Round it the way your invoice "
            "does first, so the QR and the invoice show the same amount."
        )
    return format(rounded, "f")


def _binary(name: str, value: Binary) -> bytes:
    if isinstance(value, str):
        data = value.encode("utf-8")
    elif isinstance(value, (bytes, bytearray)):
        data = bytes(value)
    else:
        raise ZatcaError(f"{name} must be bytes or text")
    if not data:
        raise ZatcaError(f"{name} must not be empty")
    return data


def _tlv(tag: int, value: bytes) -> bytes:
    if len(value) > MAX_VALUE_BYTES:
        raise ZatcaError(
            f"{TAG_NAMES[tag]} is {len(value)} bytes in UTF-8; the length field is one byte, so the maximum is "
            f"{MAX_VALUE_BYTES}"
        )
    return bytes([tag, len(value)]) + value


def encode(
    seller: str,
    vat_number: str | int,
    timestamp: str | datetime,
    total: object,
    vat: object,
    *,
    invoice_hash: Binary | None = None,
    signature: Binary | None = None,
    public_key: Binary | None = None,
    ca_signature: Binary | None = None,
    decimals: int = 2,
    strict: bool = True,
) -> str:
    """The Base64 text to put in the QR code.

    seller, vat_number, timestamp, total (with VAT) and vat are tags 1 to 5 (the "phase 1" QR).
    invoice_hash, signature, public_key and ca_signature are tags 6 to 9 (phase 2). Give tags 6,
    7 and 8 together, tag 9 only for simplified invoices and their notes. Bytes go in as they
    are, text goes in as UTF-8. ZATCA's SDK 3.4.9 writes, and ZATCA's Integration Sandbox accepted
    (9 Dec 2026), for a simplified invoice: tag 6 the invoice hash as Base64 text, tag 7 the XML
    SignatureValue as Base64 text, tag 8 the certificate's public key as DER bytes, tag 9 the
    certificate's signature as DER bytes. Both refused tag 7 as raw bytes and the layout of the older
    SDK 3.0.8.

    timestamp: the invoice's issue date and time as on the invoice, as text with no zone
    ("2026-12-09T14:20:00"): what SDK 3.4.9 writes. The same time in UTC (an aware datetime, or text
    ending in Z, "2026-12-09T11:20:00Z" for 14:20 in Saudi Arabia) is accepted too. The local time
    with a Z ("2026-12-09T14:20:00Z") made the sandbox warn that the time does not match.
    total and vat: numbers or text with at most `decimals` places (2 by default); more places
    raise an error instead of being rounded behind your back. Arabic-Indic digits are accepted.
    strict: also check the VAT number has 15 digits.
    """
    if not isinstance(decimals, int) or isinstance(decimals, bool) or decimals < 0:
        raise ZatcaError("decimals must be a whole number, 0 or more")
    fields: list[tuple[int, bytes]] = [
        (1, _text("seller", seller).encode("utf-8")),
        (2, _vat_number(vat_number, strict).encode("utf-8")),
        (3, _timestamp(timestamp).encode("ascii")),
        (4, _money("total", total, decimals).encode("ascii")),
        (5, _money("vat", vat, decimals).encode("ascii")),
    ]
    later = [(6, "invoice_hash", invoice_hash), (7, "signature", signature), (8, "public_key", public_key), (9, "ca_signature", ca_signature)]
    given = {tag for tag, _, v in later if v is not None}
    if given and not {6, 7, 8} <= given:
        missing = [name for tag, name, _ in later if tag in {6, 7, 8} and tag not in given]
        raise ZatcaError(f"tags 6 to 9 come from your signing step: invoice_hash, signature and public_key go together (missing: {missing})")
    for tag, name, value in later:
        if value is not None:
            fields.append((tag, _binary(name, value)))

    raw = b"".join(_tlv(tag, value) for tag, value in fields)
    text = base64.b64encode(raw).decode("ascii")
    if len(text) > MAX_PAYLOAD_CHARS:
        raise ZatcaError(
            f"the QR text is {len(text)} characters; the standard allows at most {MAX_PAYLOAD_CHARS}"
        )
    return text


def decode(payload: str) -> dict[str, str | bytes]:
    """Read a ZATCA QR text back into its fields (to check a QR code you scanned or built).

    Tags 1 to 5 come back as text, tags 6 to 9 as bytes, under the names of `encode`'s
    arguments. A tag the standard does not define comes back as "tag_<n>" (bytes).
    """
    try:
        raw = base64.b64decode("".join(payload.split()), validate=True)
    except (binascii.Error, ValueError, AttributeError):
        raise ZatcaError("not valid Base64 text") from None
    out: dict[str, str | bytes] = {}
    i = 0
    while i < len(raw):
        if i + 2 > len(raw):
            raise ZatcaError(f"the data stops inside the tag and length at byte {i}")
        tag, length = raw[i], raw[i + 1]
        value = raw[i + 2 : i + 2 + length]
        if len(value) != length:
            raise ZatcaError(f"tag {tag} says {length} bytes but only {len(value)} are left")
        name = TAG_NAMES.get(tag, f"tag_{tag}")
        if name in out:
            raise ZatcaError(f"tag {tag} appears twice")
        if tag in _TEXT_TAGS:
            try:
                out[name] = value.decode("utf-8")
            except UnicodeDecodeError:
                raise ZatcaError(f"tag {tag} is not valid UTF-8 text") from None
        else:
            out[name] = value
        i += 2 + length
    if not out:
        raise ZatcaError("the QR text is empty")
    return out
