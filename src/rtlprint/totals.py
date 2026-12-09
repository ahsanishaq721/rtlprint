"""Does the arithmetic of a receipt add up? Made for copying a receipt from a photo.

A digit read wrong from a photo (a 3 taken for an 8) almost always breaks a sum, and people and
AI assistants are bad at mental arithmetic. So the numbers are read first and checked after:

    from rtlprint import check_reading
    report = check_reading({"items": [{"qty": 2, "price": "6.50", "amount": "13.00"}], "total": "13.00"})
    print(report)          # one line per check: OK, NOTE, MISMATCH or MISSING
    report.ok              # True when nothing is wrong (a missing value is not "wrong")
    report.complete        # True when nothing is missing either

In the data, a key that is left out means "this receipt does not print it"; `null` (None) means
"it is printed but I could not read it". Money is Decimal, never float. A number worked out here
for a missing value is a candidate to confirm with the owner, never something read from the paper.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
import re
from typing import Any, Mapping

from ._args import suggest

CENT = Decimal("0.01")
_LIMIT = Decimal(10) ** 9
_NUMBER = re.compile(r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$")
# Arabic-Indic and Persian digits, and the Arabic decimal and thousands marks, to plain ASCII.
_ASCII = {0x660 + i: str(i) for i in range(10)} | {0x6F0 + i: str(i) for i in range(10)} | {0x66B: ".", 0x66C: ","}
_KEYS = ("items", "subtotal", "vat", "total", "vat_rate", "prices_include_vat", "paid", "change",
         "decimals", "service", "discount", "rounding", "vat_on_service")
_ITEM_KEYS = ("name", "qty", "price", "amount")


class _NotPrinted:
    def __repr__(self) -> str:
        return "NOT_PRINTED"


NOT_PRINTED: Any = _NotPrinted()  # "this receipt has no such line" (None means "printed, but unreadable")


@dataclass(frozen=True)
class Finding:
    status: str  # "ok", "note", "mismatch" or "missing"
    where: str
    text: str

    def __str__(self) -> str:
        return f"{self.status.upper():<8} {self.where}: {self.text}"


@dataclass(frozen=True)
class TotalsReport:
    findings: tuple[Finding, ...]

    def count(self, status: str) -> int:
        return sum(f.status == status for f in self.findings)

    @property
    def ok(self) -> bool:
        """Nothing is wrong. A value that could not be read is "missing", not wrong."""
        return self.count("mismatch") == 0

    @property
    def complete(self) -> bool:
        return self.ok and self.count("missing") == 0

    def __str__(self) -> str:
        head = (f"Receipt arithmetic: {self.count('ok') + self.count('note')} fine, "
                f"{self.count('mismatch')} wrong, {self.count('missing')} to confirm.")
        out = [head, *map(str, self.findings)]
        if self.count("mismatch"):
            out.append("MISMATCH: a digit was probably misread. Look at the photo again at the places named "
                       "above. Do not change a number just to make it add up. If the digits are right, the "
                       "receipt may follow a rule this check does not know (VAT worked out before a discount, "
                       "for example): tell the owner, and say it.")
        if self.count("missing"):
            out.append("MISSING: ask the owner. A number worked out here is a candidate to confirm, "
                       "not something read from the paper.")
        return "\n".join(out)


def _dec(value: object, name: str, places: int) -> Decimal | None:
    """None stays None (unreadable). Text, int and float become a Decimal; anything else is refused."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number or null, not {value!r}")
    if isinstance(value, int):
        d = Decimal(value)
    elif isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError(f"{name} must be a real number, not {value!r}")
        d = Decimal(repr(value))
    elif isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"{name} must be a real number, not {value!r}")
        d = value
    elif isinstance(value, str):
        text = value.strip().translate(_ASCII)
        if not _NUMBER.match(text):
            hint = "write only the digits, with no currency or unit" if re.search(r"[^\d.,+\-\s]", text) else \
                "use a dot for decimals; a comma only to group thousands (1,250.50)"
            raise ValueError(f"{name} must be a number, not {value!r}: {hint}")
        d = Decimal(text.replace(",", ""))
    else:
        raise ValueError(f"{name} must be a number or null, not {type(value).__name__}")
    if abs(d) >= _LIMIT:
        raise ValueError(f"{name} is too large: {value!r}")
    if d != d.quantize(Decimal(1).scaleb(-places)):
        if places == 0:
            what = "this receipt has no decimals (decimals is 0), so amounts are whole numbers"
        elif places == 2:
            what = "an amount on a receipt has at most 2 decimals"
        else:
            what = f"at most {places} decimals here"
        dots = isinstance(value, str) and re.fullmatch(r"\d{1,3}(?:\.\d{3})+", value.strip().translate(_ASCII))
        more = ("; if the dot is a thousands mark, as in 43.636 meaning 43636, write the digits without it and set "
                "decimals to 0") if dots else "; round it first and say so"
        raise ValueError(f"{name} {value!r} has too many decimals ({what}){more}")
    return d


def _p(d: Decimal, places: int = 2) -> str:
    if places == 0 and d == d.to_integral_value():
        return format(d.quantize(Decimal(1)), "f")
    return f"{d:.2f}" if d == d.quantize(CENT) else format(d.normalize(), "f")


def _n(d: Decimal) -> str:
    """A quantity or a rate: 2, 1.5, 15 (no forced decimals)."""
    return format(d.normalize(), "f")


def _q(d: Decimal, unit: Decimal = CENT) -> Decimal:
    return d.quantize(unit, ROUND_HALF_UP)


def _tol(n_items: int, unit: Decimal = CENT) -> Decimal:
    """Rounding every line can move a total by half a unit per line: one unit for 1-2 lines, 2 for 3-4..."""
    return unit * max(1, (n_items + 1) // 2)


def check_totals(
    items: list[Mapping[str, Any]],
    *,
    subtotal: Any = NOT_PRINTED,
    vat: Any = NOT_PRINTED,
    total: Any = NOT_PRINTED,
    vat_rate: Any = "15",
    prices_include_vat: bool = True,
    paid: Any = NOT_PRINTED,
    change: Any = NOT_PRINTED,
    decimals: int = 2,
    service: Any = NOT_PRINTED,
    discount: Any = NOT_PRINTED,
    rounding: Any = NOT_PRINTED,
    vat_on_service: bool = True,
) -> TotalsReport:
    """Check qty x price = amount per line, the lines against the total, the VAT split, and
    paid - total = change. Values may be text, int, float or Decimal; None = unreadable, NOT_PRINTED
    (or leaving the argument out) = not on the receipt. One VAT rate for the whole receipt.

    decimals: 2 (default), or 0 for a receipt with whole amounts only (rupiah, yen, won).
    service, discount, rounding: extra lines printed between the subtotal and the total. A discount is
    written as a positive number; rounding keeps its sign. vat_on_service: is VAT charged on the service
    line too? (default yes)."""
    if not isinstance(items, (list, tuple)) or not items:
        raise ValueError("items must be a list with at least one line")
    if not isinstance(prices_include_vat, bool):
        raise ValueError(f"prices_include_vat must be true or false, not {prices_include_vat!r}")
    if not isinstance(vat_on_service, bool):
        raise ValueError(f"vat_on_service must be true or false, not {vat_on_service!r}")
    if isinstance(decimals, bool) or not isinstance(decimals, int) or decimals not in (0, 2):
        raise ValueError(f"decimals must be 2 (like 13.50) or 0 (whole amounts only), not {decimals!r}")
    unit = CENT if decimals == 2 else Decimal(1)

    def P(d: Decimal) -> str:
        return _p(d, decimals)

    def Q(d: Decimal) -> Decimal:
        return _q(d, unit)
    rate = _dec(vat_rate if not isinstance(vat_rate, str) else vat_rate.strip().rstrip("%"), "vat_rate", 2)
    if rate is None or not 0 <= rate <= 100:
        raise ValueError(f"vat_rate must be a percentage from 0 to 100, not {vat_rate!r}")
    rate = rate / 100
    sub, vat_amt, tot, pay, chg, svc, dis, rnd = (
        None if v is None else v if v is NOT_PRINTED else _dec(v, n, decimals)
        for v, n in ((subtotal, "subtotal"), (vat, "vat"), (total, "total"), (paid, "paid"), (change, "change"),
                     (service, "service"), (discount, "discount"), (rounding, "rounding")))
    if isinstance(dis, Decimal):
        dis = abs(dis)
    out: list[Finding] = []

    def add(status: str, where: str, text: str) -> None:
        out.append(Finding(status, where, text))

    whole = [False]  # set once every amount is read: are they all whole numbers on a 2-decimal receipt?

    def compare(where: str, what: str, expected: Decimal, actual: Decimal, tol: Decimal, hint: str = "") -> None:
        diff = abs(actual - expected)
        if whole[0] and not hint and diff < 1:
            hint = ("; every amount here is a whole number: if this receipt has no decimals (rupiah, yen), "
                    "set decimals to 0")
        if diff == 0:
            add("ok", where, f"{what} = {P(actual)}")
        elif diff <= tol:
            add("note", where, f"{what}: worked out {P(expected)}, printed {P(actual)}: {P(diff)} apart, "
                               "normal when a till rounds each line")
        else:
            add("mismatch", where, f"{what}: worked out {P(expected)}, printed {P(actual)}{hint}")

    # ---- every line: qty x price = amount ------------------------------------------------------
    amounts: list[Decimal | None] = []
    guesses: list[Decimal | None] = []
    qtys: list[Decimal | None] = []
    for n, item in enumerate(items, 1):
        if not isinstance(item, Mapping):
            raise ValueError(f"items[{n - 1}] must be an object like {{\"qty\": 2, \"price\": \"6.50\", \"amount\": \"13.00\"}}")
        unknown = [k for k in item if k not in _ITEM_KEYS]
        if unknown:
            raise ValueError(f"items[{n - 1}] has unknown keys {unknown}{suggest(unknown[0], _ITEM_KEYS)}; use {', '.join(_ITEM_KEYS)}")
        if "amount" not in item:
            raise ValueError(f"items[{n - 1}] needs an 'amount' (write null if it could not be read)")
        where = f"item {n}" + (f" ({item['name']})" if isinstance(item.get("name"), str) and item["name"] else "")
        q = _dec(item.get("qty", 1), f"items[{n - 1}].qty", 4)
        p = NOT_PRINTED if "price" not in item else _dec(item["price"], f"items[{n - 1}].price", 4)
        a = _dec(item["amount"], f"items[{n - 1}].amount", decimals)
        amounts.append(a)
        qtys.append(q)
        guess: Decimal | None = None
        if p is NOT_PRINTED:
            if a is None:
                add("missing", where, "amount not read, and no unit price is printed to work it out from")
            else:
                add("ok", where, f"amount {P(a)} (no unit price printed: only the sum below checks it)")
        elif q is not None and p is not None and a is not None:
            if prices_include_vat and rate and a != Q(q * p) and abs(a - Q(q * p * (1 + rate))) <= unit:
                add("note", where, f"{_n(q)} x {P(p)} + {_n(rate * 100)}% VAT = {P(a)}: the unit price is before "
                                   "VAT and the amount is after it")
            else:
                compare(where, f"{_n(q)} x {P(p)}", Q(q * p), a, unit,
                        "; a digit in the quantity, the price or the amount was probably misread")
        elif q is not None and p is not None:
            guess = Q(q * p)
            add("missing", where, f"amount not read; {_n(q)} x {P(p)} would be {P(guess)}")
        elif p is None and q is not None and a is not None and q != 0:
            c = a / q
            clean = c == c.quantize(Decimal("0.0001"))
            add("missing", where, f"price not read; {P(a)} / {_n(q)} would be {P(c.quantize(Decimal('0.0001')))}"
                if clean else f"price not read, and {P(a)} / {_n(q)} is not a round price")
        elif q is None and p is not None and a is not None and p != 0:
            c = a / p
            clean = c == c.quantize(Decimal("0.001"))
            add("missing", where, f"quantity not read; {P(a)} / {P(p)} would be {_n(c.quantize(Decimal('0.001')))}"
                if clean else f"quantity not read, and {P(a)} / {P(p)} is not a round quantity")
        else:
            add("missing", where, "two or more values are not read, so this line cannot be checked")
        guesses.append(guess)

    values = [*amounts, sub, vat_amt, tot, pay, chg, svc, dis, rnd]
    whole[0] = decimals == 2 and all(v == v.to_integral_value() for v in values if isinstance(v, Decimal))

    # ---- service, discount and rounding lines (printed between the subtotal and the total) -------
    extras_unread = [n for n, v in (("service", svc), ("discount", dis), ("rounding", rnd)) if v is None]
    for n in extras_unread:
        add("missing", n, "is printed but not read, so the sums that include it cannot be checked")
    S, D, R = (Decimal(0) if v is NOT_PRINTED or v is None else v for v in (svc, dis, rnd))
    adj = S - D + R
    adj_text = (f" + service {P(S)}" if S else "") + (f" - discount {P(D)}" if D else "") + \
        (f" + rounding {P(R)}" if R > 0 else f" - rounding {P(-R)}" if R < 0 else "")

    # ---- the lines against the total (or the subtotal, when prices are before VAT) -------------
    # With prices before VAT the lines make the subtotal and the extras come after it, so the extras
    # only matter here when VAT is inside the prices (lines + extras = total).
    target, label = (tot, "total") if prices_include_vat else (sub, "subtotal")
    ladj = adj if prices_include_vat else Decimal(0)
    atext = adj_text if prices_include_vat else ""
    known = [a for a in amounts if a is not None]
    gaps = [i for i, a in enumerate(amounts) if a is None]
    if target is NOT_PRINTED or (prices_include_vat and extras_unread):
        pass
    elif target is None:
        seen = f"; the {len(known)} amounts add up to {P(sum(known, Decimal(0)) + ladj)}{atext}, so it would be that" \
            if not gaps else ""
        add("missing", "lines", f"the {label} is not read, so the line amounts cannot be added up against it{seen}")
    elif not gaps:
        s = sum(known, Decimal(0))
        if s + ladj == target:
            add("ok", "lines", f"{len(known)} amounts add up to {P(s)}{atext} = the {label}")
        else:
            sums = f"the {len(known)} amounts add up to {P(s)}" + (f"; with{atext} that is {P(s + ladj)}" if atext else "")
            add("mismatch", "lines", f"{sums} but the {label} is {P(target)} "
                                     "(a digit was misread, or there is a discount or rounding line that was not listed)")
    elif len(gaps) == 1:
        need = target - ladj - sum(known, Decimal(0))
        i, g = gaps[0], guesses[gaps[0]]
        after = f" (after{atext})" if atext else ""
        if g is None:
            q_i = qtys[i]
            price = ""
            if q_i:
                c = need / q_i
                if c == c.quantize(Decimal("0.0001")):
                    price = f", so the price would be {P(c.quantize(Decimal('0.0001')))}"
            add("missing", f"item {i + 1}", f"for the lines to add up to the {label} {P(target)}{after}, its amount must be {P(need)}{price}")
        elif g == need:
            add("missing", f"item {i + 1}", f"both ways agree: qty x price and the {label} say the hidden amount is {P(need)}")
        else:
            add("mismatch", f"item {i + 1}", f"qty x price says {P(g)} but the {label} says {P(need)}: "
                                              "a digit is wrong in a quantity, a price or the total")
    else:
        add("missing", "lines", f"{len(gaps)} amounts are not read, so the lines cannot be added up")

    # ---- the VAT split --------------------------------------------------------------------------
    tol = _tol(len(items), unit)
    pct = _n(rate * 100)
    if prices_include_vat:
        if tot is None and (sub is not NOT_PRINTED or vat_amt is not NOT_PRINTED):
            add("missing", "VAT", "the total is not read, so the VAT split cannot be checked")
        elif tot is not NOT_PRINTED and tot is not None:
            exp_sub = Q(tot / (1 + rate))
            exp_vat = tot - exp_sub
            how = f"{pct}% VAT inside {P(tot)}"
            for key, val, exp in (("subtotal", sub, exp_sub), ("VAT", vat_amt, exp_vat)):
                if val is None:
                    add("missing", key, f"not read; {how} would give {P(exp)}")
                elif val is not NOT_PRINTED:
                    no_vat = key == "subtotal" and val == tot and vat_amt in (NOT_PRINTED, 0)
                    compare(key, how, exp, val, tol,
                            "; if this receipt has no VAT at all, set vat_rate to 0" if no_vat else "")
            if sub not in (None, NOT_PRINTED) and vat_amt not in (None, NOT_PRINTED):
                compare("subtotal + VAT", f"{P(sub)} + {P(vat_amt)}", sub + vat_amt, tot, tol)
    else:
        base_unread = (svc is None and vat_on_service) or dis is None
        if sub is None and (vat_amt is not NOT_PRINTED or tot is not NOT_PRINTED):
            add("missing", "VAT", "the subtotal is not read, so the VAT cannot be checked")
        elif sub is not NOT_PRINTED and sub is not None:
            base = sub - D + (S if vat_on_service else Decimal(0))
            base_text = (f" - discount {P(D)}" if D else "") + (f" + service {P(S)}" if S and vat_on_service else "")
            how = f"{pct}% VAT on {P(base)}" + (f" ({P(sub)}{base_text})" if base_text else "")
            exp_vat = Q(base * rate)
            if base_unread:
                pass  # the missing service or discount is already listed above
            elif vat_amt is None:
                add("missing", "VAT", f"not read; {how} would be {P(exp_vat)}")
            elif vat_amt is not NOT_PRINTED:
                compare("VAT", how, exp_vat, vat_amt, tol,
                        "" if not base_text else "; if VAT is not charged on the service line, say so (vat_on_service false)"
                        if S and vat_on_service else "")
            if tot is None and not extras_unread:
                add("missing", "total", f"not read; subtotal{adj_text} + VAT would be "
                                        f"{P(sub + adj + (exp_vat if vat_amt in (None, NOT_PRINTED) else vat_amt))}")
            elif tot is not NOT_PRINTED and tot is not None and vat_amt not in (None, NOT_PRINTED) and not extras_unread:
                compare("total", f"{P(sub)}{adj_text} + {P(vat_amt)}", sub + adj + vat_amt, tot, tol)
            if rnd is None and extras_unread == ["rounding"] and vat_amt not in (None, NOT_PRINTED) \
                    and tot not in (None, NOT_PRINTED):
                add("missing", "rounding", f"the total {P(tot)} less ({P(sub)}{adj_text} + VAT {P(vat_amt)}) "
                                           f"would be {P(tot - (sub + adj + vat_amt))}")

    # ---- payment ---------------------------------------------------------------------------------
    if pay is not NOT_PRINTED or chg is not NOT_PRINTED:
        if tot in (None, NOT_PRINTED):
            add("missing", "payment", "the total is not known, so paid and change cannot be checked")
        elif pay is not NOT_PRINTED and chg is not NOT_PRINTED:
            if pay is not None and chg is not None:
                compare("change", f"paid {P(pay)} - total {P(tot)}", pay - tot, chg, Decimal(0),
                        "; paid and change are written as positive numbers, even when the receipt prints them "
                        "with a minus" if pay < 0 or chg < 0 else "")
            elif chg is None and pay is not None:
                add("missing", "change", f"not read; {P(pay)} - {P(tot)} would be {P(pay - tot)}")
            elif pay is None and chg is not None:
                add("missing", "paid", f"not read; {P(tot)} + change {P(chg)} would be {P(tot + chg)}")
            else:
                add("missing", "payment", "paid and change are both unread")
        else:
            add("note", "payment", "only one of paid and change is on the receipt, so there is nothing to compare")
    return TotalsReport(tuple(out))


def check_reading(data: Mapping[str, Any]) -> TotalsReport:
    """`check_totals` for a reading kept as one JSON object: {"items": [...], "total": "93.50", ...}.
    A key left out = not printed on the receipt; null = printed but unreadable."""
    if not isinstance(data, Mapping):
        raise ValueError("the reading must be an object like {\"items\": [...], \"total\": \"13.00\"}")
    unknown = [k for k in data if k not in _KEYS]
    if unknown:
        raise ValueError(f"unknown keys {unknown}{suggest(unknown[0], _KEYS)}; use {', '.join(_KEYS)}")
    if "items" not in data:
        raise ValueError("the reading needs 'items'")
    kw = {k: data[k] for k in _KEYS if k in data and k != "items"}
    return check_totals(data["items"], **kw)
