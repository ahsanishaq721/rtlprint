"""Scan-check: will the QR codes on this receipt still scan after a thermal printer has printed them?

    report = receipt.check()
    print(report)          # one line per QR code: SAFE, TIGHT or RISKY, and what to do
    assert report.ok       # False only when a QR code is RISKY

How it works: the finished receipt picture is made worse in the ways a cheap thermal print is
(a little blurry, with too much ink, with too little ink), and a QR reader (zxing-cpp) must still read every
code. This is a simulation with fixed settings, not a measurement of any printer: a real print on
your printer is still the final test.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable

from PIL import Image, ImageFilter

if TYPE_CHECKING:  # pragma: no cover
    from .receipt import Receipt

__all__ = ["CheckReport", "QRCheck", "run"]

SAFE, TIGHT, RISKY = "SAFE", "TIGHT", "RISKY"
INSTALL_HINT = 'The scan-check needs a QR reader. Install it with:  pip install "rtlprint[check]"'


def _ink(blur: float, cut: int) -> Callable[[Image.Image], Image.Image]:
    """Blur a little, then decide black or white at `cut`: a high cut means more ink, a low cut less."""

    def apply(img: Image.Image) -> Image.Image:
        return img.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: 0 if v < cut else 255)

    return apply


# name, damage. MILD is what an ordinary printer in good shape produces; HARSH is a bad day.
MILD: list[tuple[str, Callable[[Image.Image], Image.Image]]] = [
    ("the clean picture", lambda img: img),
    ("a little too much ink", _ink(0.8, 185)),
    ("a little too little ink", _ink(0.8, 70)),
]
HARSH: list[tuple[str, Callable[[Image.Image], Image.Image]]] = [
    ("a lot of ink", _ink(1.0, 205)),
    ("very little ink", _ink(1.0, 50)),
]


@dataclass
class QRCheck:
    number: int  # 1 for the first QR code on the receipt
    modules: int  # squares along one side
    dots: int  # printer dots per square
    verdict: str  # SAFE, TIGHT or RISKY
    failed: list[str] = field(default_factory=list)  # which damage tests it did not survive
    advice: str = ""

    def __str__(self) -> str:
        head = f"QR {self.number}: {self.verdict}  ({self.modules} squares, {self.dots} dots each)"
        return f"{head}\n    {self.advice}" if self.advice else head


@dataclass
class CheckReport:
    items: list[QRCheck]

    @property
    def ok(self) -> bool:
        """True when no QR code is RISKY (TIGHT still counts as ok, with a warning)."""
        return all(i.verdict != RISKY for i in self.items)

    @property
    def safe(self) -> bool:
        return all(i.verdict == SAFE for i in self.items)

    def __str__(self) -> str:
        if not self.items:
            return "No QR codes on this receipt."
        lines = [str(i) for i in self.items]
        lines.append("(A simulation of blur, too much ink and too little ink, not a real printer.)")
        return "\n".join(lines)


def _reader():
    try:
        import zxingcpp
    except ImportError:
        raise ImportError(INSTALL_HINT) from None
    return zxingcpp


def _found(zxing, img: Image.Image) -> Counter:
    return Counter(r.bytes for r in zxing.read_barcodes(img) if r.format == zxing.BarcodeFormat.QRCode)


def _passes(zxing, picture: Image.Image, expected: list[bytes]) -> list[bool]:
    """For each expected QR code (in order): was it read? Equal codes are matched one to one."""
    found = _found(zxing, picture)
    used: Counter = Counter()
    out = []
    for payload in expected:
        used[payload] += 1
        out.append(used[payload] <= found[payload])
    return out


def _advice(verdict: str, dots: int, failed: list[str]) -> str:
    if verdict == SAFE:
        return ""
    if verdict == TIGHT:
        return (
            "It scans if the printer is in good shape, but not when the ink is very dark or very light. "
            "For some safety margin use wider paper or less data (squares of 4+ dots)."
        )
    if dots < 3:
        return f"The squares are only {dots} dot(s) wide, too small for a thermal print. Use wider paper, less data (a link or an id instead of the full text), or error='L'."
    if failed and failed[0] == MILD[0][0]:
        return "It does not scan even as a clean picture. Please report this at the project's issues page with the data you used."
    return "It fails on a slightly imperfect print. Use wider paper or less data."


def run(receipt: "Receipt") -> CheckReport:
    zxing = _reader()
    qrs = receipt._qrs
    if not qrs:
        return CheckReport([])
    base = receipt.image().convert("L")
    expected = [payload for payload, _ in qrs]
    failed: list[list[str]] = [[] for _ in qrs]
    harsh_failed: list[list[str]] = [[] for _ in qrs]
    for name, damage in MILD:
        for i, ok in enumerate(_passes(zxing, damage(base), expected)):
            if not ok:
                failed[i].append(name)
    for name, damage in HARSH:
        for i, ok in enumerate(_passes(zxing, damage(base), expected)):
            if not ok:
                harsh_failed[i].append(name)

    items = []
    for i, (_, symbol) in enumerate(qrs):
        verdict = RISKY if failed[i] else TIGHT if harsh_failed[i] else SAFE
        items.append(QRCheck(i + 1, symbol.modules, symbol.scale, verdict, failed[i] + harsh_failed[i], _advice(verdict, symbol.scale, failed[i])))
    return CheckReport(items)
