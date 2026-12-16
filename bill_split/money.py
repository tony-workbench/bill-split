"""Money rules. No model here: everything is plain arithmetic on what the reader copied.

- parse(): turn a price as printed ("45.000", "$12.50", "(3.00)") into whole minor units.
- check(): do the items add up to the subtotal, and subtotal plus charges to the total?
  If not, name the line that most likely was misread, or say a line may be missing.
- split(): each person's items (shared items evenly, or by the parts given), then tax, tip,
  service and discounts in proportion to their items, rounded so the shares add up exactly
  to the total (largest remainder).
"""
from __future__ import annotations

import re
from fractions import Fraction

CHARGE_KINDS = ("tax", "service", "tip", "discount", "rounding", "other")


class ReadError(ValueError):
    """A printed amount that cannot be turned into money."""


def _clean(text) -> tuple[str, bool]:
    s = str(text).strip().replace("−", "-")
    neg = s.startswith("-") or s.endswith("-") or (s.startswith("(") and s.endswith(")"))
    if re.search(r"\d[^0-9.,\s]+\s*\d", s):
        raise ReadError(f"ambiguous amount: {text!r}")
    if "-" in s:
        if s.count("-") != 1 or re.search(r"\d.*-.*\d", s):
            raise ReadError(f"ambiguous sign: {text!r}")
        neg = True
    s = re.sub(r"[^0-9.,]", "", s)
    return s, neg


def decimals_of(amounts) -> int:
    """2 if any amount is printed with cents (a separator followed by exactly 1-2 digits at the end), else 0."""
    for a in amounts:
        if a is None:
            continue
        try:
            s, _ = _clean(a)
        except ReadError:
            # Let parse() identify which line needs correction.
            continue
        if re.search(r"[.,]\d{1,2}$", s):
            return 2
    return 0


def parse(text, decimals: int) -> int:
    """Whole minor units. A separator followed by 3 digits is a thousands separator;
    a final separator followed by 1-2 digits is the decimal point."""
    if text is None:
        raise ReadError("missing")
    if "?" in str(text):
        raise ReadError(f"a digit could not be read in {text!r}")
    s, neg = _clean(text)
    if not re.search(r"\d", s):
        raise ReadError(f"no digits in {text!r}")
    m = re.search(r"[.,](\d{1,2})$", s)
    if m:
        whole, frac = s[: m.start()], m.group(1).ljust(2, "0")
    else:
        whole, frac = s, "00"
    if re.search(r"[.,](?!\d{3}(?:[.,]|$))", whole):
        raise ReadError(f"odd separators in {text!r}")
    whole = re.sub(r"[.,]", "", whole) or "0"
    if decimals == 0 and frac != "00":
        raise ReadError(f"cents on a receipt without cents: {text!r}")
    units = int(whole) * 100 + int(frac) if decimals == 2 else int(whole)
    return -units if neg else units


def fmt(units: int, decimals: int, currency: str | None = None) -> str:
    sign = "-" if units < 0 else ""
    u = abs(units)
    body = f"{u // 100:,}.{u % 100:02d}" if decimals == 2 else f"{u:,}"
    sym = {"USD": "$", "EUR": "€", "GBP": "£"}.get((currency or "").upper())
    if sym:
        return f"{sign}{sym}{body}"
    return f"{sign}{body}" + (f" {currency}" if currency else "")


def _one_slip(a: int, b: int) -> bool:
    """True if b could be a misread of a: one digit changed, one digit dropped or added, or two neighbours swapped."""
    x, y = str(abs(a)), str(abs(b))
    if x == y:
        return False
    if len(x) == len(y):
        diff = [i for i in range(len(x)) if x[i] != y[i]]
        if len(diff) == 1:
            return True
        return len(diff) == 2 and diff[1] == diff[0] + 1 and x[diff[0]] == y[diff[1]] and x[diff[1]] == y[diff[0]]
    short, long_ = (x, y) if len(x) < len(y) else (y, x)
    if len(long_) - len(short) != 1:
        return False
    return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))


def suspects(values: list[int], gap: int) -> list[int]:
    """Indexes of values that, read as value+gap instead, differ by one digit slip (a likely misread)."""
    return [i for i, v in enumerate(values) if v + gap >= 0 and _one_slip(v, v + gap)]


def check(lines: list[int], subtotal: int | None, charges: list[int], total: int | None) -> dict:
    """Code's yes/no on whether a reading adds up. Returns {"ok": True} or a problem:
    {"ok": False, "where": "items"|"total"|"missing_total", "gap": int, "suspect": ("line"|"subtotal"|"charge"|"total", index) or None}."""
    items = sum(lines)
    if total is None:
        return {"ok": False, "where": "missing_total", "gap": 0, "suspect": None}
    if not lines:
        return {"ok": False, "where": "no_items", "gap": 0, "suspect": None}
    if subtotal is not None and items != subtotal:
        # some receipts print a charge (a member discount, say) above the subtotal: the order on paper is
        # unknown, so accept any split of the charges into "before the subtotal" and "after" that adds up exactly
        if len(charges) <= 8:
            for mask in range(1, 1 << len(charges)):
                before = sum(c for i, c in enumerate(charges) if mask >> i & 1)
                if items + before == subtotal and subtotal + sum(charges) - before == total:
                    return {"ok": True}
        gap = subtotal - items                  # how much the lines would need to change
        s = suspects(lines, gap)
        if len(s) == 1:
            return {"ok": False, "where": "items", "gap": gap, "suspect": ("line", s[0])}
        either = [("line", i) for i in s] if 1 < len(s) <= 3 else []
        # or the subtotal itself was misread, and the lines plus charges make the total
        if items + sum(charges) == total:
            return {"ok": False, "where": "items", "gap": gap, "suspect": ("subtotal", 0)}
        return {"ok": False, "where": "items", "gap": gap, "suspect": None, "either": either}
    base = items
    if base + sum(charges) != total:
        gap = total - base - sum(charges)
        cands = [("line", i) for i in suspects(lines, gap)] if subtotal is None else []
        cands += [("charge", i) for i in suspects(charges, gap)]
        cands += [("total", 0)] if _one_slip(total, total - gap) else []
        return {"ok": False, "where": "total", "gap": gap, "suspect": cands[0] if len(cands) == 1 else None,
                "either": cands if 1 < len(cands) <= 3 else []}
    return {"ok": True}


def largest_remainder(exact: dict[str, Fraction], total: int) -> dict[str, int]:
    """Round each exact share to whole minor units so they add up to total exactly.
    Floors first, then one unit each to the largest remainders (ties: name order)."""
    floor = {k: (v.numerator // v.denominator) for k, v in exact.items()}
    left = total - sum(floor.values())
    order = sorted(exact, key=lambda k: (-(exact[k] - floor[k]), k))
    for k in order[:left]:
        floor[k] += 1
    return floor


def split(lines: list[int], who: list[dict[str, Fraction]], total: int) -> dict:
    """lines: item amounts in minor units. who[i]: person -> part of line i (parts of a line sum to 1).
    total: what the group pays (receipt total plus any tip the user added).
    Returns {"shares": {person: units}, "items": {person: Fraction units of items}}."""
    if len(lines) != len(who):
        raise ValueError("each receipt line needs its own allocation")
    items_total = sum(lines)
    if items_total <= 0:
        raise ValueError("no item amounts to split by")
    mine: dict[str, Fraction] = {}
    for amount, parts in zip(lines, who):
        if amount == 0 and not parts:
            continue
        if any(part < 0 for part in parts.values()) or sum(parts.values()) != 1:
            raise ValueError("each line must be shared out completely with non-negative parts")
        for person, part in parts.items():
            mine[person] = mine.get(person, Fraction(0)) + part * amount
    exact = {p: v * total / items_total for p, v in mine.items()}   # tax, tip, service, discounts in proportion
    shares = largest_remainder(exact, total)
    assert sum(shares.values()) == total
    return {"shares": shares, "items": mine, "exact": exact}
