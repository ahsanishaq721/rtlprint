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
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .receipt import Receipt

_TOP_KEYS = {"paper", "direction", "font_size", "margin", "line_spacing", "threshold", "lines"}
_KINDS = ("title", "text", "row", "total", "divider", "space", "logo", "qr", "zatca_qr")
_ZATCA_REQUIRED = ("seller", "vat_number", "timestamp", "total", "vat")
_ZATCA_KEYS = set(_ZATCA_REQUIRED) | {"invoice_hash", "signature", "public_key", "ca_signature", "decimals", "strict"}
_OPTIONS = {
    "title": {"scale"},
    "text": {"align", "bold", "scale"},
    "row": {"bold", "scale", "widths"},
    "total": set(),
    "divider": set(),
    "space": set(),
    "logo": {"width", "align", "dither", "invert"},
    "qr": {"align", "size", "error"},
    "zatca_qr": {"align", "size", "error"},
}


class TemplateError(ValueError):
    """The template does not describe a valid receipt. The message says where."""


def from_dict(data: Any, base_dir: str | Path | None = None) -> Receipt:
    """Build a Receipt from a template dict. A relative logo path is looked up in base_dir
    (default: the current folder); `load` passes the template file's own folder."""
    if not isinstance(data, dict):
        raise TemplateError("the template must be a JSON object")
    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise TemplateError(f"unknown top-level keys: {sorted(unknown)}")
    lines = data.get("lines")
    if not isinstance(lines, list) or not lines:
        raise TemplateError("'lines' must be a non-empty list")
    try:
        r = Receipt(**{k: v for k, v in data.items() if k != "lines"})
    except (TypeError, ValueError) as e:
        raise TemplateError(str(e)) from None

    for i, line in enumerate(lines):
        where = f"lines[{i}]"
        if not isinstance(line, dict):
            raise TemplateError(f"{where} must be an object")
        kinds = [k for k in _KINDS if k in line]
        if len(kinds) != 1:
            raise TemplateError(f"{where} needs exactly one of {list(_KINDS)}")
        kind = kinds[0]
        value = line[kind]
        opts = {k: v for k, v in line.items() if k != kind}
        bad = set(opts) - _OPTIONS[kind]
        if bad:
            raise TemplateError(f"{where}: unknown options for {kind}: {sorted(bad)}")
        try:
            if kind in ("title", "text"):
                if not isinstance(value, (str, int, float)):
                    raise TemplateError(f"{where}.{kind} must be text")
                getattr(r, kind)(str(value), **opts)
            elif kind in ("row", "total"):
                if not isinstance(value, list) or not all(isinstance(c, (str, int, float)) for c in value):
                    raise TemplateError(f"{where}.{kind} must be a list of texts or numbers")
                if kind == "total":
                    if len(value) != 2:
                        raise TemplateError(f"{where}.total needs [label, amount]")
                    r.total(*value)
                else:
                    r.row(*value, **opts)
            elif kind == "logo":
                if not isinstance(value, str) or not value.strip():
                    raise TemplateError(f"{where}.logo must be a file path or a 'data:image/png;base64,...' text")
                if not value.startswith("data:") and not Path(value).is_absolute() and base_dir is not None:
                    value = str(Path(base_dir) / value)
                r.logo(value, **opts)
            elif kind == "qr":
                if not isinstance(value, (str, int, float)) or isinstance(value, bool) or value == "":
                    raise TemplateError(f"{where}.qr must be the text to put in the QR code")
                r.qr(str(value), **opts)
            elif kind == "zatca_qr":
                if not isinstance(value, dict):
                    raise TemplateError(f"{where}.zatca_qr must be an object with {list(_ZATCA_REQUIRED)}")
                extra = set(value) - _ZATCA_KEYS
                if extra:
                    raise TemplateError(f"{where}.zatca_qr: unknown fields: {sorted(extra)}")
                missing = [k for k in _ZATCA_REQUIRED if k not in value]
                if missing:
                    raise TemplateError(f"{where}.zatca_qr: missing fields: {missing}")
                r.zatca_qr(**value, **opts)
            elif kind == "divider":
                r.divider(value if isinstance(value, str) else "dashed")
            else:
                r.space(None if value is True else int(value))
        except TemplateError:
            raise
        except (TypeError, ValueError) as e:  # ZatcaError is a ValueError
            raise TemplateError(f"{where}: {e}") from None
    return r


def load(path: str | Path) -> Receipt:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise TemplateError(f"file not found: {p}") from None
    except json.JSONDecodeError as e:
        raise TemplateError(f"{p.name} is not valid JSON (line {e.lineno}, column {e.colno})") from None
    return from_dict(data, base_dir=p.parent)
