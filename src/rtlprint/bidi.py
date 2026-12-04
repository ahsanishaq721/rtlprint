"""Split one line of text into direction runs and put them in visual order.

This is a small, line-level subset of the Unicode Bidirectional Algorithm (UAX #9)
that covers what receipts contain: Arabic/Urdu/Persian words, Latin words, numbers,
prices, percentages and currency signs. It does not handle explicit embedding
controls (LRE, RLE, isolates) or multi-paragraph text.

Each run is shaped separately (HarfBuzz needs logical order), then drawn left to
right in the order this module returns.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

# Internal classes
_R = "R"  # strong right-to-left (Arabic, Urdu, Hebrew letters)
_L = "L"  # strong left-to-right (Latin letters)
_N = "N"  # number (European or Arabic-Indic digits)
_S = "S"  # separator inside a number: , . : / + -
_T = "T"  # terminator next to a number: % and currency signs
_M = "M"  # combining mark: takes the class of the letter before it
_O = "O"  # neutral: space, punctuation, symbols


@dataclass(frozen=True)
class Run:
    text: str
    level: int

    @property
    def rtl(self) -> bool:
        return self.level % 2 == 1


def _char_class(ch: str) -> str:
    b = unicodedata.bidirectional(ch)
    if b in ("R", "AL"):
        return _R
    if b == "L":
        return _L
    if b in ("EN", "AN"):
        return _N
    if b in ("ES", "CS"):
        return _S
    if b == "ET":
        return _T
    if b == "":
        # Not in this Python's Unicode database. The one that matters for receipts is
        # U+20C1 SAUDI RIYAL SIGN (Unicode 17); treat unknown code points like
        # currency signs so they stay next to their number.
        return _T
    if b == "NSM":
        return _M
    return _O


def first_strong_rtl(text: str) -> bool | None:
    """True if the first strong letter is right-to-left, False if left-to-right, None if none."""
    for ch in text:
        c = _char_class(ch)
        if c == _R:
            return True
        if c == _L:
            return False
    return None


def _resolve(text: str, base_rtl: bool) -> list[int]:
    cls = []
    for ch in text:
        c = _char_class(ch)
        if c == _M:
            c = cls[-1] if cls else _O
        cls.append(c)
    n = len(cls)

    # W4: one separator between two digits joins the number (1,250.50 or 12:30)
    for i in range(1, n - 1):
        if cls[i] == _S and cls[i - 1] == _N and cls[i + 1] == _N:
            cls[i] = _N
    # W5: terminators next to a number join it (15% or the riyal sign before/after an amount)
    changed = True
    while changed:
        changed = False
        for i in range(n):
            if cls[i] == _T and ((i > 0 and cls[i - 1] == _N) or (i + 1 < n and cls[i + 1] == _N)):
                cls[i] = _N
                changed = True
    # W6: leftover separators and terminators are neutral
    cls = [_O if c in (_S, _T) else c for c in cls]

    # W7: a number after a left-to-right letter (or at the start of an LTR line) is LTR text
    prev_strong = _R if base_rtl else _L
    for i, c in enumerate(cls):
        if c in (_R, _L):
            prev_strong = c
        elif c == _N and prev_strong == _L:
            cls[i] = _L

    # N1/N2: neutrals between two runs of the same direction take it; numbers count as RTL
    def strong_dir(c: str) -> str:
        return _R if c in (_R, _N) else _L

    i = 0
    while i < n:
        if cls[i] != _O:
            i += 1
            continue
        j = i
        while j < n and cls[j] == _O:
            j += 1
        before = strong_dir(cls[i - 1]) if i > 0 else (_R if base_rtl else _L)
        after = strong_dir(cls[j]) if j < n else (_R if base_rtl else _L)
        fill = before if before == after else (_R if base_rtl else _L)
        for k in range(i, j):
            cls[k] = fill
        i = j

    # I1/I2: embedding levels
    base = 1 if base_rtl else 0
    levels = []
    for c in cls:
        if base % 2 == 0:
            levels.append(base + 1 if c == _R else base + 2 if c == _N else base)
        else:
            levels.append(base if c == _R else base + 1)
    return levels


def visual_runs(text: str, base_rtl: bool) -> list[Run]:
    """Runs of the line in visual order (left to right on paper)."""
    if not text:
        return []
    levels = _resolve(text, base_rtl)

    runs: list[Run] = []
    start = 0
    for i in range(1, len(text) + 1):
        if i == len(text) or levels[i] != levels[start]:
            runs.append(Run(text[start:i], levels[start]))
            start = i

    # L2: from the highest level down to the lowest odd level, reverse every
    # sequence of runs at that level or higher
    highest = max(r.level for r in runs)
    lowest_odd = min((r.level for r in runs if r.level % 2 == 1), default=highest + 1)
    for lvl in range(highest, lowest_odd - 1, -1):
        i = 0
        while i < len(runs):
            if runs[i].level >= lvl:
                j = i
                while j < len(runs) and runs[j].level >= lvl:
                    j += 1
                runs[i:j] = reversed(runs[i:j])
                i = j
            else:
                i += 1
    return runs
