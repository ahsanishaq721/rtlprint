"""Build a Receipt from a JSON-style dict, so agents, n8n flows and other languages can use it.

{
  "paper": "80mm", "direction": "rtl",
  "lines": [
    {"title": "..."},
    {"text": "...", "align": "center", "bold": false},
    {"row": ["item", "qty", "price"], "widths": [3, 1, 1.4]},
    {"divider": "dashed"},
    {"total": ["label", "amount"]},
    {"space": 10},
    {"logo": "logo.png", "width": "50%", "align": "center"},
    {"qr": "https://example.com/r/123", "align": "center", "size": 200},
    {"zatca_qr": {"seller": "...", "vat_number": "...", "timestamp": "2026-12-05T10:30:00Z",
                  "total": "48.50", "vat": "6.33"}}
  ]
}

A bad template raises TemplateError listing EVERY problem found, each with where it is
("lines[3].scale: ..."), so a person or an AI agent can fix them all in one go.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ._args import suggest
from .receipt import Receipt

_TOP_KEYS = ("paper", "direction", "font_size", "margin", "line_spacing", "threshold", "lines")
_KINDS = ("title", "text", "row", "total", "divider", "space", "logo", "qr", "zatca_qr")
_ZATCA_REQUIRED = ("seller", "vat_number", "timestamp", "total", "vat")
_ZATCA_KEYS = _ZATCA_REQUIRED + ("invoice_hash", "signature", "public_key", "ca_signature", "decimals", "strict")
_OPTIONS = {
    "title": ("scale",),
    "text": ("align", "bold", "scale"),
    "row": ("bold", "scale", "widths"),
    "total": (),
    "divider": (),
    "space": (),
    "logo": ("width", "align", "dither", "invert"),
    "qr": ("align", "size", "error"),
    "zatca_qr": ("align", "size", "error"),
}
_MAX_SHOWN = 20  # problems listed in the message; all of them stay in .errors


class TemplateError(ValueError):
    """The template does not describe a valid receipt.

    .errors is the list of every problem found, each starting with where it is, like
    "lines[2].scale: ...". The message shows them all (up to 20)."""

    def __init__(self, errors: str | list[str]):
        self.errors = [errors] if isinstance(errors, str) else list(errors)
        if len(self.errors) == 1:
            msg = self.errors[0]
        else:
            shown = self.errors[:_MAX_SHOWN]
            more = len(self.errors) - len(shown)
            msg = f"{len(self.errors)} problems in the template:\n" + "\n".join(f"- {e}" for e in shown)
            if more:
                msg += f"\n- ... and {more} more"
        super().__init__(msg)


def _unknown(keys: set, allowed: tuple[str, ...]) -> str:
    return ", ".join(f"{k!r}{suggest(k, allowed)}" for k in sorted(keys, key=str))


def from_dict(data: Any, base_dir: str | Path | None = None, *, allow_files: bool | str | Path = True) -> Receipt:
    """Build a Receipt from a template dict.

    base_dir: where a relative logo path is looked up (default: the current folder); `load`
    passes the template file's own folder.
    allow_files: which logo files the template may open.
      True (default): any file (your own templates).
      False: none; a logo must be 'data:image/png;base64,...' text. Use it when the template comes
        from someone you do not fully trust (a web form, a webhook, an AI agent).
      A folder: only files inside that folder (relative paths start there; '..' and links that
        lead outside are refused).
    """
    if not isinstance(allow_files, (bool, str, Path)):
        raise TypeError("allow_files must be True, False or a folder")
    if not isinstance(allow_files, bool):
        root = Path(allow_files).resolve()
        if not root.is_dir():
            raise ValueError(f"allow_files folder does not exist: {root}")
        base_dir, allow_files = root, root
    if not isinstance(data, dict):
        raise TemplateError("the template must be a JSON object, like {\"lines\": [{\"text\": \"Hello\"}]}")

    errors: list[str] = []
    unknown = set(data) - set(_TOP_KEYS)
    if unknown:
        errors.append(f"unknown top-level keys: {_unknown(unknown, _TOP_KEYS)}; allowed: {', '.join(_TOP_KEYS)}")
    lines = data.get("lines")
    if not isinstance(lines, list) or not lines:
        errors.append("'lines' must be a non-empty list, like [{\"text\": \"Hello\"}]")
    r = None
    try:
        r = Receipt(**{k: v for k, v in data.items() if k in _TOP_KEYS and k != "lines"})
    except (TypeError, ValueError) as e:
        errors.append(str(e))
    if r is None or not isinstance(lines, list):
        # The lines depend on the paper and font size, so they are checked once those are right.
        raise TemplateError(errors)

    for i, line in enumerate(lines):
        problem = _add_line(r, line, f"lines[{i}]", base_dir, allow_files)
        if problem:
            errors.append(problem)
    if errors:
        raise TemplateError(errors)
    return r


def _add_line(r: Receipt, line: Any, where: str, base_dir: str | Path | None, allow_files: bool | Path) -> str | None:
    """Add one line to the receipt. Returns the problem as text, or None when it worked."""
    if not isinstance(line, dict):
        return f"{where} must be an object, like {{\"text\": \"Hello\"}}"
    kinds = [k for k in _KINDS if k in line]
    if len(kinds) != 1:
        if kinds:
            return f"{where} has {kinds}: a line is exactly one of {', '.join(_KINDS)}; put each in its own line"
        return f"{where} needs exactly one of {', '.join(_KINDS)}; got {_unknown(set(line), _KINDS) or 'nothing'}"
    kind = kinds[0]
    value = line[kind]
    opts = {k: v for k, v in line.items() if k != kind}
    bad = set(opts) - set(_OPTIONS[kind])
    if bad:
        allowed = ", ".join(_OPTIONS[kind]) or "none"
        return f"{where}: unknown options for {kind}: {_unknown(bad, _OPTIONS[kind])}; allowed: {allowed}"
    try:
        if kind in ("title", "text"):
            getattr(r, kind)(value, **opts)
        elif kind in ("row", "total"):
            if not isinstance(value, list):
                return f"{where}.{kind} must be a list of texts or numbers, like [\"Coffee\", \"12.50\"]"
            if kind == "total":
                if len(value) != 2:
                    return f"{where}.total needs [label, amount], got {len(value)} items"
                r.total(*value)
            else:
                r.row(*value, **opts)
        elif kind == "logo":
            if not isinstance(value, str) or not value.strip():
                return f"{where}.logo must be a file path or a 'data:image/png;base64,...' text"
            if not value.startswith("data:"):
                if allow_files is False:
                    return f"{where}.logo: files are not allowed here; send the logo as 'data:image/png;base64,...' text"
                if not Path(value).is_absolute() and base_dir is not None:
                    value = str(Path(base_dir) / value)
                if isinstance(allow_files, Path):
                    try:
                        inside = Path(value).resolve().is_relative_to(allow_files)
                    except (OSError, ValueError):
                        inside = False
                    if not inside:
                        return (f"{where}.logo: only files inside {allow_files} may be used; "
                                "put the logo there or send it as 'data:image/png;base64,...' text")
            r.logo(value, **opts)
        elif kind == "qr":
            if not isinstance(value, (str, int, float)) or isinstance(value, bool) or value == "":
                return f"{where}.qr must be the text to put in the QR code"
            r.qr(str(value), **opts)
        elif kind == "zatca_qr":
            if not isinstance(value, dict):
                return f"{where}.zatca_qr must be an object with {', '.join(_ZATCA_REQUIRED)}"
            extra = set(value) - set(_ZATCA_KEYS)
            if extra:
                return f"{where}.zatca_qr: unknown fields: {_unknown(extra, _ZATCA_KEYS)}; allowed: {', '.join(_ZATCA_KEYS)}"
            missing = [k for k in _ZATCA_REQUIRED if k not in value]
            if missing:
                return f"{where}.zatca_qr: missing fields: {', '.join(missing)}"
            r.zatca_qr(**value, **opts)
        elif kind == "divider":
            r.divider("dashed" if value is True else value)
        else:
            if value is None or value is False:
                return f"{where}.space must be a number of dots, or true for the default gap"
            r.space(None if value is True else value)
    except (TypeError, ValueError) as e:  # ZatcaError is a ValueError
        return f"{where}: {e}"
    return None


def load(path: str | Path, *, allow_files: bool | str | Path = True) -> Receipt:
    """Read a JSON template file. A relative logo path is looked up next to the file."""
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise TemplateError(f"file not found: {p}") from None
    except UnicodeDecodeError:
        raise TemplateError(f"{p.name} is not UTF-8 text; save it as UTF-8") from None
    except json.JSONDecodeError as e:
        raise TemplateError(f"{p.name} is not valid JSON (line {e.lineno}, column {e.colno}): {e.msg}") from None
    return from_dict(data, base_dir=p.parent, allow_files=allow_files)
