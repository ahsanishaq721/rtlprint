"""RtlPrint: Urdu, Arabic and English receipts for thermal (ESC/POS) printers."""

__version__ = "0.1.0.dev0"

from .receipt import PAPER_DOTS, LookalikeWarning, Receipt  # noqa: E402
from . import zatca  # noqa: E402
from .qr import QRTooSmallWarning  # noqa: E402
from .template import TemplateError, from_dict, load  # noqa: E402
from .text import MissingGlyphWarning  # noqa: E402
from .totals import NOT_PRINTED, TotalsReport, check_reading, check_totals  # noqa: E402

__all__ = [
    "Receipt", "PAPER_DOTS", "from_dict", "load", "TemplateError",
    "MissingGlyphWarning", "QRTooSmallWarning", "LookalikeWarning", "zatca", "__version__",
    "check_totals", "check_reading", "TotalsReport", "NOT_PRINTED",
]
