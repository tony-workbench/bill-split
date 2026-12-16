"""Independent answer calculator for tests/blind/blind_v3.jsonl (written by the test-set writer).

Works only from each case's `truth` (what the photo shows) and `assign` (who had what, taken
from the message), following the rules in docs/test-sets.md:
  - amounts in whole smallest units (truth.decimals 0 = rupiah, 2 = cents), exact fractions;
  - each item line goes to its people evenly, or by the parts given ({"ana": 2, "you": 1});
  - amount paid = printed total, or subtotal + charges when no total line (subtotal alone if no charges);
  - a tip asked in the message: percent of the sum of item lines, rounded half up, or a fixed amount;
    it is added to the amount paid;
  - share = person's items x amount paid / sum of item lines, then largest-remainder rounding
    (round all down, one unit each to the largest leftovers) so shares add up exactly.

    python tests/blind/writer_calc_v3.py tests/blind/blind_v3.jsonl            # check every expect
    python tests/blind/writer_calc_v3.py tests/blind/blind_v3.jsonl --write    # fill in expect
"""
from __future__ import annotations

import json
import re
import sys
from fractions import Fraction


def units(text, decimals):
    """'37,500.00' (decimals 2) -> 3750000; '1071.000' (decimals 0) -> 1071000; '-25' -> -25."""
    if text is None:
        return None
    s = str(text).strip()
    neg = s.startswith("-") or s.endswith("-") or s.startswith("(")
    digits = re.sub(r"[^0-9]", "", s)
    if not digits:
        raise ValueError(f"no digits in {text!r}")
    value = int(digits)
    # every printed amount in these receipts shows all its decimals, so the digits are already
    # in smallest units; guard against an amount printed without its decimals.
    if decimals and not re.search(r"[.,]\d{%d}$" % decimals, s.rstrip("-").strip()):
        value *= 10 ** decimals
    return -value if neg else value


def amount_paid(truth):
    d = truth.get("decimals", 0)
    if truth.get("total") is not None:
        return units(truth["total"], d)
    charges = sum(units(a, d) for _, a in truth.get("charges", []))
    if truth.get("subtotal") is not None:
        return units(truth["subtotal"], d) + charges
    return sum(units(a, d) for _, a in truth["lines"]) + charges


def adds_up(truth):
    """Item lines make the subtotal (if printed) and subtotal/items + charges make the total (if printed)."""
    d = truth.get("decimals", 0)
    items = sum(units(a, d) for _, a in truth["lines"])
    base = items
    if truth.get("subtotal") is not None:
        sub = units(truth["subtotal"], d)
        if sub != items:
            return False
        base = sub
    if truth.get("total") is not None:
        charges = sum(units(a, d) for _, a in truth.get("charges", []))
        return base + charges == units(truth["total"], d)
    return True


def tip_units(tip, items, decimals):
    if not tip:
        return 0
    if "percent" in tip:
        exact = Fraction(items) * Fraction(str(tip["percent"])) / 100
        return int(exact + Fraction(1, 2)) if exact >= 0 else -int(-exact + Fraction(1, 2))
    return units(tip["amount"], decimals)


def split(case):
    truth, assign = case["truth"], case["assign"]
    d = truth.get("decimals", 0)
    people = assign["people"]
    lines = [units(a, d) for _, a in truth["lines"]]
    items_total = sum(lines)
    owed = {p: Fraction(0) for p in people}
    for i, amount in enumerate(lines):
        who = assign["lines"].get(str(i))
        if who is None:
            if amount != 0:
                raise ValueError(f"{case['id']}: line {i} ({truth['lines'][i][0]}) has no owner")
            continue
        parts = {p: 1 for p in who} if isinstance(who, list) else dict(who)
        n = sum(parts.values())
        for p, k in parts.items():
            if p not in owed:
                raise ValueError(f"{case['id']}: {p} not in people")
            owed[p] += Fraction(amount * k, n)
    paid = amount_paid(truth) + tip_units(assign.get("tip"), items_total, d)
    exact = {p: owed[p] * paid / items_total for p in people}
    floors = {p: exact[p].numerator // exact[p].denominator for p in people}
    left = paid - sum(floors.values())
    order = sorted(people, key=lambda p: (-(exact[p] - floors[p]), people.index(p)))
    for p in order[:left]:
        floors[p] += 1
    assert sum(floors.values()) == paid
    return paid, {p: str(v) for p, v in floors.items()}


def main(path, write=False):
    cases = [json.loads(l) for l in open(path) if l.strip()]
    problems = 0
    for c in cases:
        if c["kind"] == "doesnt_add_up":
            want = {"outcome": "flag", "bad": c["expect"].get("bad")}
            if adds_up(c["truth"]):
                print(f"{c['id']}: marked flag but its truth adds up"); problems += 1
            if write:
                c["expect"] = want
            continue
        if not adds_up(c["truth"]):
            print(f"{c['id']}: truth does not add up"); problems += 1
        paid, shares = split(c)
        want = {"outcome": "split", "total": str(paid), "shares": shares}
        if write:
            c["expect"] = want
        elif c.get("expect") != want:
            print(f"{c['id']}: expect {c.get('expect')} != computed {want}"); problems += 1
    if write:
        with open(path, "w") as fh:
            for c in cases:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"{len(cases)} cases, {problems} problems")
    return problems


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1], "--write" in sys.argv) else 0)
