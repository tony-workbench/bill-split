"""Blind-set writer's own calculator (independent of the agent).

Works out expect.total and expect.shares for every case in a blind .jsonl from
`truth` (what the photo shows) and `assign` (who had what), following the rules in
docs/test-sets.md:

  1. each item line goes to its people, evenly or by the parts given;
  2. tax / service / receipt tip / discount / rounding are spread in proportion to items:
     exact share = person's items x amount paid / sum of item lines;
  3. a tip asked for in the message is percent x sum of item lines, rounded half up
     (or a fixed amount), added to the receipt total;
  4. shares are rounded down, then the largest leftovers get one unit each;
  5. a line priced 0 needs no owner;
  6. a receipt that does not add up is not split (outcome "flag").

All money is integer smallest units; all fractions are exact.

  python tests/blind/writer_calc_v1.py tests/blind/blind_v1.jsonl          # check
  python tests/blind/writer_calc_v1.py tests/blind/blind_v1.jsonl --write  # fill expect
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from fractions import Fraction


def amount(text, decimals: int = 0) -> int:
    """A printed amount ("35.000", "Rp 1.950", "37,500.00", "8.500,00", "-45") in smallest units."""
    s = str(text).strip()
    neg = s.startswith("-") or s.endswith("-") or (s.startswith("(") and s.endswith(")") and s != "(0)")
    body = re.sub(r"[^0-9.,]", "", s)
    digits = re.sub(r"[^0-9]", "", body)
    if not digits:
        raise ValueError(f"no amount in {text!r}")
    value = int(digits)
    if decimals:
        m = re.search(r"[.,](\d+)$", body)
        if not (m and len(m.group(1)) == decimals):
            value *= 10 ** decimals  # printed without its cents
    return -value if neg else value


def adds_up(truth) -> tuple[bool, str | None]:
    """(True, None) if the receipt adds up, else (False, which part looks off)."""
    dec = truth.get("decimals", 0)
    items = sum(amount(p, dec) for _, p in truth["lines"])
    charges = sum(amount(v, dec) for _, v in truth.get("charges", []))
    total = amount(truth["total"], dec)
    if truth.get("subtotal") is not None:
        sub = amount(truth["subtotal"], dec)
        if items != sub:
            return False, "items != subtotal"
        if sub + charges != total:
            return False, "subtotal + charges != total"
        return True, None
    if items + charges != total:
        return False, "items + charges != total"
    return True, None


def tip_units(tip, item_sum: int, decimals: int) -> int:
    if not tip:
        return 0
    if "percent" in tip:
        exact = Fraction(item_sum) * Fraction(str(tip["percent"])) / 100
        return int(exact + Fraction(1, 2)) if exact >= 0 else -int(-exact + Fraction(1, 2))
    return amount(tip["amount"], decimals)


def split(truth, assign) -> tuple[int, dict[str, int]]:
    dec = truth.get("decimals", 0)
    people = [p.lower() for p in assign["people"]]
    lines = truth["lines"]
    owed = {p: Fraction(0) for p in people}
    for i, (name, price) in enumerate(lines):
        units = amount(price, dec)
        who = assign["lines"].get(str(i))
        if who is None:
            if units != 0:
                raise ValueError(f"line {i} {name!r} ({price}) has no owner")
            continue
        parts = {w.lower(): 1 for w in who} if isinstance(who, list) else {k.lower(): int(v) for k, v in who.items()}
        for w in parts:
            if w not in owed:
                raise ValueError(f"line {i}: {w!r} is not in people")
        whole = sum(parts.values())
        for w, n in parts.items():
            owed[w] += Fraction(units * n, whole)
    for k in assign["lines"]:
        if not 0 <= int(k) < len(lines):
            raise ValueError(f"assign line {k} out of range")
    item_sum = sum(amount(p, dec) for _, p in lines)
    paid = amount(truth["total"], dec) + tip_units(assign.get("tip"), item_sum, dec)
    exact = {p: owed[p] * paid / item_sum for p in people}
    floors = {p: exact[p].numerator // exact[p].denominator for p in people}
    left = paid - sum(floors.values())
    order = sorted(people, key=lambda p: (-(exact[p] - floors[p]), people.index(p)))
    for p in order[:left]:
        floors[p] += 1
    assert sum(floors.values()) == paid
    return paid, floors


def expect_for(case) -> dict:
    truth = case["truth"]
    if case["kind"] == "doesnt_add_up":
        ok, why = adds_up(truth)
        if ok:
            raise ValueError(f"{case['id']}: flag case adds up")
        return {"outcome": "flag", "bad": case["expect"]["bad"]}
    ok, why = adds_up(truth)
    if not ok:
        raise ValueError(f"{case['id']}: truth does not add up ({why})")
    paid, shares = split(truth, case["assign"])
    return {"outcome": "split", "total": str(paid), "shares": {k: str(v) for k, v in shares.items()}}


def main(argv):
    path = argv[1]
    write = "--write" in argv
    cases = [json.loads(l) for l in open(path) if l.strip()]
    problems = []
    ids = Counter(c["id"] for c in cases)
    problems += [f"duplicate id {i}" for i, n in ids.items() if n > 1]
    src = Counter((c["source"]["split"], c["source"]["index"]) for c in cases)
    problems += [f"source {s} used {n} times" for s, n in src.items() if n > 2]
    per_kind = Counter((c["kind"], c["source"]["split"], c["source"]["index"]) for c in cases)
    problems += [f"source {k[1:]} used twice in {k[0]}" for k, n in per_kind.items() if n > 1]
    if any(c["source"]["split"] == "validation" for c in cases):
        problems.append("validation split used")
    for c in cases:
        try:
            e = expect_for(c)
        except Exception as ex:  # noqa: BLE001
            problems.append(f"{c['id']}: {ex}")
            continue
        if write:
            c["expect"] = e
        elif c.get("expect") != e:
            problems.append(f"{c['id']}: expect differs: file {c.get('expect')} vs calc {e}")
    kinds = Counter(c["kind"] for c in cases)
    if write and not problems:
        with open(path, "w") as fh:
            for c in cases:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"{len(cases)} cases {dict(kinds)}; {len(src)} receipts")
    for p in problems:
        print("PROBLEM", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
