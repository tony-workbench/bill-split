"""From what the models copied to everyone's share. Every decision here is code.

settle(reading, mapping, usual_tip) returns one of
  {"status": "split", "shares": [...], "total": ..., ...}   shares add up to the total exactly
  {"status": "flag", ...}   the receipt as read does not add up: which line looks wrong, never a split
  {"status": "ask", ...}    something only the user can say (who had a line, an unreadable price, a second tip)
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from . import money

MAX_TIP_PCT = 50


def name_of(n: str) -> str:
    n = re.sub(r"\s+", " ", str(n or "").strip().lower())
    return "you" if n in ("i", "me", "myself", "my", "you") else n


def show(n: str) -> str:
    return "You" if n == "you" else n[:1].upper() + n[1:]


def _amounts(reading: dict) -> list:
    out = [l.get("price") for l in reading.get("lines", [])]
    out += [c.get("amount") for c in reading.get("charges", [])]
    return out + [reading.get("subtotal"), reading.get("total")]


def fold_item_discounts(reading: dict) -> dict:
    """A negative line right under an item is that item's own discount: fold it into the item,
    so it goes to whoever had the item. Anything that cannot be folded is left for parse_reading to refuse."""
    lines = [dict(l) for l in reading.get("lines") or []]
    dec = money.decimals_of(_amounts(reading))
    out = []
    for l in lines:
        try:
            v = money.parse(l.get("price"), dec)
        except money.ReadError:
            out.append(l)
            continue
        if v < 0 and out:
            try:
                prev = money.parse(out[-1].get("price"), dec)
            except money.ReadError:
                out.append(l)
                continue
            if prev + v >= 0:
                u = prev + v
                out[-1] = {**out[-1], "price": f"{u // 100}.{u % 100:02d}" if dec == 2 else str(u),
                           "item": f"{out[-1].get('item') or '?'} (after {l.get('item') or 'discount'})"}
                continue
        out.append(l)
    return {**reading, "lines": out}


def _amount_fields(reading: dict):
    """(path, text) for every amount in a reading."""
    for i, l in enumerate(reading.get("lines") or []):
        yield ("lines", i, "price"), l.get("price")
    for i, c in enumerate(reading.get("charges") or []):
        yield ("charges", i, "amount"), c.get("amount")
    yield ("subtotal",), reading.get("subtotal")
    yield ("total",), reading.get("total")


def _put(reading: dict, path, value) -> dict:
    r = {**reading, "lines": [dict(l) for l in reading.get("lines") or []],
         "charges": [dict(c) for c in reading.get("charges") or []]}
    if len(path) == 1:
        r[path[0]] = value
    else:
        r[path[0]][path[1]][path[2]] = value
    return r


def fill_unclear_digit(reading: dict) -> tuple[dict, str | None]:
    """The model writes "?" for a digit it cannot see. If exactly one amount has exactly one such digit,
    and exactly one digit 0-9 makes the receipt add up, code uses that digit and says so. Otherwise nothing changes."""
    unclear = [(path, text) for path, text in _amount_fields(reading) if text is not None and "?" in str(text)]
    if len(unclear) != 1 or str(unclear[0][1]).count("?") != 1:
        return reading, None
    path, text = unclear[0]
    fits = []
    for d in "0123456789":
        r = _put(reading, path, str(text).replace("?", d))
        try:
            p = parse_reading(r)
        except money.ReadError:
            continue
        if p["total"] is not None and money.check(p["lines"], p["subtotal"], p["charges"], p["total"])["ok"]:
            fits.append((d, r))
    if len(fits) != 1:
        return reading, None
    d, r = fits[0]
    where = "the total" if path == ("total",) else "the subtotal" if path == ("subtotal",) else (
        f"line {path[1] + 1}" if path[0] == "lines" else f"the {reading['charges'][path[1]].get('label') or 'charge'}")
    return r, f"one digit of {where} was hard to read; {str(text).replace('?', d)} is the only reading that adds up"


def parse_reading(reading: dict) -> dict:
    """Numbers out of the copied text. Raises money.ReadError naming the part that could not be read."""
    dec = money.decimals_of(_amounts(reading))
    lines = []
    for i, l in enumerate(reading.get("lines") or []):
        try:
            lines.append(money.parse(l.get("price"), dec))
        except money.ReadError as e:
            raise money.ReadError(f"the price of line {i + 1} ({l.get('item') or '?'})") from e
    charges, labels = [], []
    tip_line = service = False
    for c in reading.get("charges") or []:
        if c.get("included"):
            continue
        kind = c.get("kind") if c.get("kind") in money.CHARGE_KINDS else "other"
        try:
            v = money.parse(c.get("amount"), dec)
        except money.ReadError as e:
            raise money.ReadError(f"the {c.get('label') or kind} amount") from e
        charges.append(-abs(v) if kind == "discount" else v)
        labels.append(c.get("label") or kind)
        tip_line |= kind == "tip"
        service |= kind == "service"
    sub = reading.get("subtotal")
    tot = reading.get("total")
    try:
        subtotal = money.parse(sub, dec) if sub not in (None, "") else None
    except money.ReadError as e:
        raise money.ReadError("the subtotal") from e
    try:
        total = money.parse(tot, dec) if tot not in (None, "") else None
    except money.ReadError as e:
        raise money.ReadError("the total") from e
    if total is None and subtotal is not None and not charges:
        total = subtotal                      # no total line and nothing added: the subtotal is what is paid
    if any(v < 0 for v in lines):
        bad = next(i for i, v in enumerate(lines) if v < 0)
        raise money.ReadError(f"negative:line {bad + 1} ({reading['lines'][bad].get('item') or '?'})")
    return {"decimals": dec, "lines": lines, "charges": charges, "labels": labels,
            "subtotal": subtotal, "total": total, "tip_line": tip_line, "service": service}


def flag_text(reading: dict, p: dict, chk: dict) -> str:
    f = lambda u: money.fmt(u, p["decimals"], reading.get("currency"))  # noqa: E731
    names = [l.get("item") or f"line {i + 1}" for i, l in enumerate(reading["lines"])]
    items = sum(p["lines"])
    if chk["where"] == "missing_total":
        return "I can't find the total on this receipt, so I can't check it adds up. What does the total say?"
    if chk["where"] == "no_items":
        return "I can't find any items on this receipt. Could you send a clearer photo?"
    if chk["where"] == "items":
        head = f"The items add up to {f(items)}, but the subtotal says {f(p['subtotal'])}."
    else:
        base = p["subtotal"] if p["subtotal"] is not None else items
        parts = " + ".join([f(base)] + [f"{lab} {f(v)}" for lab, v in zip(p["labels"], p["charges"])])
        head = f"{parts} = {f(base + sum(p['charges']))}, but the total says {f(p['total'])}."
    s = chk["suspect"]
    if s and s[0] == "line":
        i = s[1]
        tail = f" Line {i + 1}, {names[i]} {f(p['lines'][i])}, looks misread: {f(p['lines'][i] + chk['gap'])} would make it add up. What does that line say?"
    elif s and s[0] == "charge":
        i = s[1]
        tail = f" The {p['labels'][i]} line, {f(p['charges'][i])}, looks misread. What does it say?"
    elif s and s[0] == "subtotal":
        tail = " The subtotal looks misread. What does it say?"
    elif s and s[0] == "total":
        tail = " The total looks misread. What does it say?"
    elif chk.get("either"):
        def part(c):
            if c[0] == "line":
                return f"line {c[1] + 1} ({names[c[1]]} {f(p['lines'][c[1]])})"
            return "the total" if c[0] == "total" else f"the {p['labels'][c[1]]} line ({f(p['charges'][c[1]])})"
        ws = [part(c) for c in chk["either"]]
        tail = f" {', '.join(ws[:-1])} or {ws[-1]} looks misread. What does the paper say?"
        tail = tail[0] + tail[1].upper() + tail[2:]
    else:
        tail = " A line may be cut off, missing or misread. Which one is it?"
    return head + tail + " I won't split a receipt that doesn't add up."


def who_had(reading: dict, mapping: dict) -> tuple[list[dict[str, Fraction]] | None, list[int], list[str]]:
    """Per line: person -> part (parts of a line add up to 1). Returns (who, unassigned line indexes, people)."""
    n = len(reading["lines"])
    people = [name_of(x) for x in mapping.get("people") or [] if name_of(x)]
    weights: list[dict[str, Fraction]] = [dict() for _ in range(n)]
    for e in mapping.get("lines") or []:
        try:
            i = int(e.get("line")) - 1
        except (TypeError, ValueError):
            continue
        if not 0 <= i < n:
            continue
        names = [name_of(x) for x in e.get("who") or [] if name_of(x)]
        parts = e.get("parts")
        try:
            ok = isinstance(parts, list) and len(parts) == len(names) and all(Fraction(str(x)) > 0 for x in parts)
        except (ValueError, ZeroDivisionError):
            ok = False
        ws = [Fraction(str(x)) for x in parts] if ok else [Fraction(1)] * len(names)
        for who, w in zip(names, ws):
            weights[i][who] = weights[i].get(who, Fraction(0)) + w
            if who not in people:
                people.append(who)
    rest = [name_of(x) for x in mapping.get("rest") or [] if name_of(x)]
    for x in rest:
        if x not in people:
            people.append(x)
    unassigned = []
    for i in range(n):
        if not weights[i] and rest:
            weights[i] = {x: Fraction(1) for x in rest}
        if not weights[i]:
            unassigned.append(i)
    who = [{k: v / sum(w.values()) for k, v in w.items()} if w else {} for w in weights]
    return who, unassigned, people


def _pct(text) -> Decimal | None:
    m = re.fullmatch(r"\s*([0-9]+(?:[.,][0-9]+)?)\s*%?\s*", str(text))
    return Decimal(m.group(1).replace(",", ".")) if m else None


def apply_fixes(reading: dict, mapping: dict) -> dict:
    """The user's own corrections of what the receipt says ("line 3 is 15,000") replace what was copied."""
    r = {**reading, "lines": [dict(l) for l in reading.get("lines") or []],
         "charges": [dict(c) for c in reading.get("charges") or []]}
    for fx in mapping.get("fixes") or []:
        what, amount = str(fx.get("what", "")).strip().lower(), fx.get("amount")
        if amount in (None, ""):
            continue
        if what in ("subtotal", "total"):
            r[what] = amount
        elif what.isdigit() and 1 <= int(what) <= len(r["lines"]):
            r["lines"][int(what) - 1]["price"] = amount
        elif what.startswith("charge"):
            name = what.split(":", 1)[-1].strip()
            hits = [c for c in r["charges"] if name and (name in str(c.get("label") or "").lower() or name == c.get("kind"))]
            if len(hits) == 1:          # only when it names exactly one charge
                hits[0]["amount"] = amount
    return r


def settle(reading: dict, mapping: dict, usual_tip: str | None = None) -> dict:
    reading = apply_fixes(reading, mapping)
    reading, filled = fill_unclear_digit(reading)
    cur = reading.get("currency")
    try:
        p = parse_reading(reading)
    except money.ReadError as e:
        if str(e).startswith("negative:"):
            return {"status": "ask", "reason": "unreadable",
                    "message": f"{str(e)[9].upper()}{str(e)[10:]} shows a negative price. What does it say?"}
        return {"status": "ask", "reason": "unreadable", "message": f"I can't read {e} on this receipt. What does it say?"}
    f = lambda u: money.fmt(u, p["decimals"], cur)  # noqa: E731
    chk = money.check(p["lines"], p["subtotal"], p["charges"], p["total"])
    if not chk["ok"]:
        base = p["subtotal"] if p["subtotal"] is not None else sum(p["lines"])
        sums = {"items": sum(p["lines"]), "subtotal": p["subtotal"], "charges": [[lab, v] for lab, v in zip(p["labels"], p["charges"])],
                "total": p["total"], "adds_to": base + sum(p["charges"])}
        return {"status": "flag", "reason": chk["where"], "check": chk, "sums": sums, "currency": cur,
                "decimals": p["decimals"], "message": flag_text(reading, p, chk)}
    if p["total"] <= 0:
        return {"status": "ask", "reason": "zero_total", "message": "The total is zero, so there is nothing to split."}
    if sum(p["lines"]) <= 0:
        return {"status": "ask", "reason": "no_items",
                "message": "I can't see any priced items on this receipt, so I can't tell who owes what. What did each person have?"}

    who, unassigned, people = who_had(reading, mapping)
    unassigned = [i for i in unassigned if p["lines"][i] != 0]     # a free line needs no owner
    if unassigned:
        names = ", ".join(reading["lines"][i].get("item") or f"line {i + 1}" for i in unassigned)
        return {"status": "ask", "reason": "unassigned", "lines": unassigned, "message": f"Who had {names}?"}

    items = sum(p["lines"])
    tip, tip_note = 0, ""
    t = mapping.get("tip") or {}
    confirmed = mapping.get("tip_confirmed") is True
    if (t.get("percent") or t.get("amount")) and p["tip_line"] and not confirmed:
        return {"status": "ask", "reason": "double_tip",
                "message": "The receipt already has a tip line. Add your tip on top of it? Say yes with the tip, or no."}
    if t.get("percent") not in (None, ""):
        pct = _pct(t["percent"])
        if pct is None or (pct > MAX_TIP_PCT and not confirmed):
            return {"status": "ask", "reason": "big_tip", "message": f"A tip of {t['percent']}%? Please confirm the tip."}
        tip = int((Decimal(items) * pct / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        tip_note = f"tip {pct:g}%"
    elif t.get("amount") not in (None, ""):
        try:
            tip = money.parse(t["amount"], p["decimals"])
        except money.ReadError:
            return {"status": "ask", "reason": "unreadable", "message": "How much tip should I add?"}
        if tip < 0 or (tip * 100 > items * MAX_TIP_PCT and not confirmed):
            return {"status": "ask", "reason": "big_tip", "message": f"A tip of {f(tip)}? Please confirm the tip."}
        tip_note = "tip"
    elif usual_tip and not (p["tip_line"] or p["service"]):
        pct = _pct(usual_tip)
        if pct is not None and 0 < pct <= MAX_TIP_PCT:
            tip = int((Decimal(items) * pct / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
            tip_note = f"your usual tip {pct:g}%"

    pay = p["total"] + tip
    out = money.split(p["lines"], who, pay)
    order = [x for x in people if x in out["shares"]] + sorted(set(out["shares"]) - set(people))
    shares = [{"person": x, "amount": out["shares"][x], "shown": f(out["shares"][x]),
               "items": [i for i, w in enumerate(who) if x in w]} for x in order]
    assert sum(s["amount"] for s in shares) == pay
    def had(s):
        parts = []
        for i in s["items"]:
            name = (reading["lines"][i].get("item") or f"line {i + 1}").strip()
            part = who[i][s["person"]]
            parts.append(name if part == 1 else f"{part.numerator}/{part.denominator} {name}")
        return ", ".join(parts)
    if len(shares) > 1 and all(len(w) == len(shares) and len(set(w.values())) == 1 for w in who if w):
        lead = ", ".join(f"{show(s['person'])} {s['shown']}" for s in shares) + " (everything shared evenly)"
    else:
        lead = "; ".join(f"{show(s['person'])} {s['shown']} ({had(s)})" for s in shares)
    how = f"receipt {f(p['total'])} + {tip_note} {f(tip)}" if tip else "the receipt total"
    return {"status": "split", "currency": cur, "decimals": p["decimals"], "receipt_total": p["total"], "tip": tip,
            "tip_note": tip_note, "total": pay, "shares": shares, "who": [{k: str(v) for k, v in w.items()} for w in who],
            "message": f"{lead}. Adds up to {f(pay)} ({how}). Tax{' and tip' if tip or p['tip_line'] or p['service'] else ''} split in proportion to what each person had."
                       + (f" Note: {filled}." if filled else "")}
