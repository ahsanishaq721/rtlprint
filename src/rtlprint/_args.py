"""Checks for the values a developer (or an AI agent, or an n8n flow) passes in.

One rule for every argument: a bad value raises ValueError at the call, with a message that
names the argument, says what it got and what would work. Nothing bad reaches the drawing code,
so nobody sees a Python traceback from deep inside Pillow or FreeType.

Numbers may come as text ("1.5", "26") because JSON from forms, n8n and AI agents often carries
numbers in quotes. True and False are never numbers here (in Python, True == 1).
"""

from __future__ import annotations

import difflib
import math
from typing import Iterable

ALIGNS = ("start", "center", "end")


def number(value: object, name: str, lo: float | None = None, hi: float | None = None, whole: bool = False) -> float:
    """A finite number in [lo, hi]. Accepts int, float or a number written as text."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{name} must be a number, not {value!r}")
    if isinstance(value, str):
        text = value.strip()
        try:
            value = float(text)
        except ValueError:
            raise ValueError(f"{name} must be a number, not {text!r}") from None
    elif not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number, not {type(value).__name__}")
    v = float(value)
    if not math.isfinite(v):
        raise ValueError(f"{name} must be a real number, not {value!r}")
    if whole and not v.is_integer():
        raise ValueError(f"{name} must be a whole number, not {value!r}")
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        if hi is None:
            raise ValueError(f"{name} must be {_show(lo)} or more, not {_show(v)}")
        if lo is None:
            raise ValueError(f"{name} must be {_show(hi)} or less, not {_show(v)}")
        raise ValueError(f"{name} must be between {_show(lo)} and {_show(hi)}, not {_show(v)}")
    return v


def whole(value: object, name: str, lo: int | None = None, hi: int | None = None) -> int:
    return int(number(value, name, lo, hi, whole=True))


def flag(value: object, name: str) -> bool:
    """True or False. The text "true" / "false" is accepted too, so a JSON "false" in quotes
    does not quietly turn into True (any non-empty text is truthy in Python)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().lower() == "true"
    raise ValueError(f"{name} must be true or false, not {value!r}")


def choice(value: object, name: str, options: Iterable[str], hints: dict[str, str] | None = None) -> str:
    """One of a few words, ignoring case and spaces around it."""
    options = tuple(options)
    text = value.strip().lower() if isinstance(value, str) else None
    if text in options:
        return text
    msg = f"{name} must be one of {', '.join(options)}, not {value!r}"
    if hints and text in hints:
        msg += f" ({hints[text]})"
    elif text:
        close = difflib.get_close_matches(text, options, n=1, cutoff=0.6)
        if close:
            msg += f" (did you mean {close[0]!r}?)"
    return _raise(msg)


def align(value: object, rtl: bool) -> str:
    side = "right" if rtl else "left"
    other = "left" if rtl else "right"
    hint = f"start is the {side} side of this receipt and end is the {other} side"
    return choice(value, "align", ALIGNS, {"left": hint, "right": hint, "centre": "use 'center'", "middle": "use 'center'"})


def text(value: object, name: str) -> str:
    """Text for a line or a cell. Numbers are fine (a price like 12.5); True, None, lists are not."""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    raise ValueError(f"{name} must be text or a number, not {value!r}")


def suggest(word: str, options: Iterable[str]) -> str:
    """' (did you mean 'text'?)' for a likely typo, else ''."""
    close = difflib.get_close_matches(str(word), list(options), n=1, cutoff=0.6)
    return f" (did you mean {close[0]!r}?)" if close else ""


def _show(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def _raise(msg: str):
    raise ValueError(msg)
