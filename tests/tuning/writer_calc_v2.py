"""Independent calculator for the blind_v2 test set (written by the test writer from docs/test-sets.md).

For each case it reads `truth` (what the photo shows) and `assign` (who had what, from the message)
and works out `expect.total` and `expect.shares`:
  - amounts become whole smallest units (decimals 0 -> rupiah, 2 -> cents);
  - each item line goes to its people, evenly or by the parts given;
  - amount paid = receipt total (or subtotal + charges, or the item sum) + any tip asked in the message;
    a percent tip is that percent of the item-line sum, rounded half up;
  - a person's exact share = their items x amount paid / item-line sum (exact fractions);
  - shares are floored, then the leftover units go one each to the largest remainders.
Cases with expect.outcome == "flag" only get their truth checked for NOT adding up.

    python tests/blind/writer_calc_v2.py tests/blind/blind_v2.jsonl          # check
    python tests/blind/writer_calc_v2.py tests/blind/blind_v2.jsonl --write  # fill expect in place
"""
from __future__ import annotations

import json
import re
import sys
from fractions import Fraction


def units(text: str, decimals: int) -> int:
    """'35.000' -> 35000 (decimals 0); '45,000.00' -> 4500000 (decimals 2); '(1.500)' or '-1.500' -> negative."""
    s = str(text).strip()
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    digits = re.sub(r"[^0-9]", "", s)
    if not digits:
        raise ValueError(f"no digits in amount {text!r}")
    n = int(digits)
    if decimals and not re.search(r"[.,]\d{%d}$" % decimals, s.rstrip(")")):
        n *= 10 ** decimals  # printed without the decimal part
    return -n if neg else n


def round_half_up(fr: Fraction) -> int:
    return int((fr + Fraction(1, 2)) // 1)


def receipt_numbers(truth):
    d = int(truth.get("decimals", 0))
    lines = [units(a, d) for _, a in truth["lines"]]
    item_sum = sum(lines)
    sub = units(truth["subtotal"], d) if truth.get("subtotal") else None
    charges = sum(units(a, d) for _, a in truth.get("charges") or [])
    tot = units(truth["total"], d) if truth.get("total") else None
    return d, lines, item_sum, sub, charges, tot


def adds_up(truth) -> tuple[bool, str]:
    d, lines, item_sum, sub, charges, tot = receipt_numbers(truth)
    if sub is not None and item_sum != sub:
        return False, f"items {item_sum} != subtotal {sub}"
    base = sub if sub is not None else item_sum
    if tot is not None and base + charges != tot:
        return False, f"subtotal {base} + charges {charges} != total {tot}"
    return True, "ok"


def compute(case):
    truth, a = case["truth"], case["assign"]
    d, lines, item_sum, sub, charges, tot = receipt_numbers(truth)
    base = sub if sub is not None else item_sum
    paid = tot if tot is not None else base + charges
    tip = a.get("tip")
    if tip:
        if "percent" in tip:
            paid += round_half_up(Fraction(tip["percent"]) / 100 * item_sum)
        else:
            paid += units(tip["amount"], d)
    people = a["people"]
    own = {p: Fraction(0) for p in people}
    for i, amt in enumerate(lines):
        who = a["lines"].get(str(i))
        if amt == 0 and not who:
            continue
        if not who:
            raise ValueError(f"{case['id']}: line {i} has no owner")
        parts = {p: 1 for p in who} if isinstance(who, list) else dict(who)
        tot_parts = sum(parts.values())
        for p, k in parts.items():
            if p not in own:
                raise ValueError(f"{case['id']}: unknown person {p}")
            own[p] += Fraction(amt * k, tot_parts)
    assert sum(own.values()) == item_sum
    exact = {p: own[p] * paid / item_sum for p in people}
    floor = {p: int(exact[p] // 1) for p in people}
    left = paid - sum(floor.values())
    order = sorted(people, key=lambda p: (-(exact[p] - floor[p]), people.index(p)))
    for p in order[:left]:
        floor[p] += 1
    assert sum(floor.values()) == paid
    for p in people:
        if own[p] == 0:
            raise ValueError(f"{case['id']}: {p} has no items")
    return paid, {p: str(floor[p]) for p in people}


def main(path, write=False):
    cases = [json.loads(l) for l in open(path) if l.strip()]
    bad = 0
    for c in cases:
        ok, why = adds_up(c["truth"])
        if c["expect"]["outcome"] == "flag":
            if ok:
                print(f"{c['id']}: flag case but truth adds up"); bad += 1
            continue
        if not ok:
            print(f"{c['id']}: truth does not add up ({why})"); bad += 1
            continue
        paid, shares = compute(c)
        want = {"outcome": "split", "total": str(paid), "shares": shares}
        if write:
            c["expect"] = want
        elif c["expect"] != want:
            print(f"{c['id']}: expect {c['expect']} != computed {want}"); bad += 1
    if write:
        with open(path, "w") as fh:
            for c in cases:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"{len(cases)} cases, {bad} problems")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1], "--write" in sys.argv) else 0)
