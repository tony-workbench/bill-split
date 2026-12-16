"""CORD v2 labels in this project's receipt fields, and whether they add up.

    python scripts/cord_truth.py validation      # one line per receipt: index, kinds, adds up?
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bill_split import money, split  # noqa: E402
import receipts  # noqa: E402


def first(v):
    return v[0] if isinstance(v, list) else v


def to_reading(gt):
    menu = gt.get("menu") or []
    menu = menu if isinstance(menu, list) else [menu]
    lines = []
    for m in menu:
        if first(m.get("price")) not in (None, ""):
            lines.append({"item": first(m.get("nm")), "qty": first(m.get("cnt")), "price": first(m.get("price"))})
        for s in (m.get("sub") or []) if isinstance(m.get("sub"), list) else [m.get("sub")] if m.get("sub") else []:
            if first(s.get("price")) not in (None, ""):
                lines.append({"item": first(s.get("nm")), "qty": first(s.get("cnt")), "price": first(s.get("price"))})
    st = gt.get("sub_total") or {}
    charges = []
    for k, kind in (("tax_price", "tax"), ("service_price", "service"), ("discount_price", "discount"), ("othersvc_price", "other"), ("etc", "other")):
        if first(st.get(k)) not in (None, ""):
            charges.append({"label": k, "kind": kind, "amount": first(st.get(k))})
    tot = gt.get("total") or {}
    return {"lines": lines, "subtotal": first(st.get("subtotal_price")), "charges": charges, "total": first(tot.get("total_price"))}


def adds_up(r):
    try:
        p = split.parse_reading(r)
    except money.ReadError as e:
        return f"unreadable {e}"
    c = money.check(p["lines"], p["subtotal"], p["charges"], p["total"])
    return "ok" if c["ok"] else c["where"]


if __name__ == "__main__":
    t = receipts._shard(sys.argv[1])
    for i in range(t.num_rows):
        r = to_reading(receipts.cord(sys.argv[1], i)[1])
        kinds = ",".join(sorted({c["kind"] for c in r["charges"]}))
        print(i, len(r["lines"]), kinds or "-", adds_up(r))
