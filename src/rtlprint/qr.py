"""QR codes for receipts: choose a size that scans on thermal paper, and draw it."""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import segno
from PIL import Image

QUIET_MODULES = 4  # white border the QR standard asks for, in modules
MIN_MODULE_DOTS = 3  # under this the scan-check says RISKY (in its simulation, not on a real printer)
COMFORT_MODULE_DOTS = 4  # from here the scan-check says SAFE; 3 dots is TIGHT
MAX_MODULE_DOTS = 6  # about 3 cm for a typical invoice QR on 203 dpi paper; bigger only wastes paper
ERROR_LEVELS = ("L", "M", "Q", "H")


class QRTooSmallWarning(UserWarning):
    """The QR code fits the paper only with very small dots, so a phone may not scan the print."""


@dataclass
class Symbol:
    """A QR code ready to draw: `modules` squares a side, each `scale` dots wide."""

    matrix: list[bytes]
    modules: int
    scale: int
    error: str

    @property
    def size(self) -> int:
        return self.modules * self.scale

    def image(self) -> Image.Image:
        """The symbol as a grayscale image: 255 where a dot prints, 0 elsewhere."""
        n = self.modules
        flat = b"".join(bytes(255 if cell else 0 for cell in row) for row in self.matrix)
        return Image.frombytes("L", (n, n), flat).resize((self.size, self.size), Image.NEAREST)


def _make(data: str | bytes, error: str) -> tuple[list[bytes], int]:
    try:
        code = segno.make(data, error=error, micro=False)
    except segno.DataOverflowError:
        raise ValueError("there is too much data for any QR code (the limit is about 2,900 bytes): send a link or an id instead") from None
    return [bytes(row) for row in code.matrix], code.symbol_size(scale=1, border=0)[0]


def build(
    data: str | bytes,
    paper_width: int,
    size: int | None = None,
    error: str | None = None,
) -> Symbol:
    """Make a QR code for `data` that fits paper `paper_width` dots wide.

    size: the width in dots you want (rounded down to whole dots per square, so the edges stay
    sharp). Default: as big as fits, at most 6 dots per square.
    error: "L", "M", "Q" or "H". Default: "M", dropped to "L" only when that makes the squares
    bigger and they would otherwise be under 4 dots (bigger squares scan better than more repair data).
    """
    if isinstance(data, str):
        if not data:
            raise ValueError("the QR code needs some data")
    elif not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError("the QR code needs some data (text or bytes)")
    if error is not None and error not in ERROR_LEVELS:
        raise ValueError(f"error must be one of {ERROR_LEVELS}, not {error!r}")
    if size is not None and (isinstance(size, bool) or not isinstance(size, int) or size < 1):
        raise ValueError("size must be a number of dots, 1 or more")

    def scale_for(modules: int) -> int:
        room = paper_width // (modules + 2)  # at least 1 square of white on each side, plus the paper margin
        if size is not None:
            return min(room, size // modules)
        return min(room, MAX_MODULE_DOTS)

    level = error or "M"
    matrix, modules = _make(data, level)
    scale = scale_for(modules)
    if error is None and scale < COMFORT_MODULE_DOTS and level != "L":
        low_matrix, low_modules = _make(data, "L")
        low_scale = scale_for(low_modules)
        if low_scale > scale:
            level, matrix, modules, scale = "L", low_matrix, low_modules, low_scale
    if size is not None and size < modules:
        raise ValueError(f"size {size} dots is smaller than the {modules} squares this data needs")
    if scale < 1:
        raise ValueError(
            f"this QR code is {modules} squares wide and does not fit paper {paper_width} dots wide: "
            "use less data or wider paper"
        )
    if scale < MIN_MODULE_DOTS:
        warnings.warn(
            f"each QR square is only {scale} dot(s) wide (this data needs {modules} squares on {paper_width} dots of paper); "
            "it may not scan. Use less data, error='L', or wider paper.",
            QRTooSmallWarning,
            stacklevel=3,
        )
    return Symbol(matrix, modules, scale, level)
