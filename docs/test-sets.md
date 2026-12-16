# Test set format

Every test case is one JSON object per line (`.jsonl`). The photo is not stored; `source` says where it comes from and `edits` how it was changed, and `scripts/receipts.py build <file>` rebuilds it.

```json
{"id": "b-clean-01",
 "kind": "clean | tip_line | shared | doesnt_add_up | hard",
 "source": {"dataset": "cord-v2", "split": "test", "index": 12},
 "edits": [],
 "message": "Ana had the fried rice, I had the iced tea and Ben had the rest",
 "truth": {"lines": [["NASI GORENG", "35.000"], ["ES TEH", "8.000"]], "subtotal": "43.000",
           "charges": [["tax", "4.300"]], "total": "47.300", "decimals": 0},
 "expect": {"outcome": "split", "total": "47300", "shares": {"ana": "38500", "you": "8800"}},
 "note": "why this case is here, in a few words"}
```

- `truth` is what the photo really says (before any edit for `doesnt_add_up`, the edited value after). Amounts as printed.
- `expect.total` and `expect.shares` are whole smallest units (cents for a receipt with cents, whole rupiah for one without), as strings. Names are lowercase first names; the person who sent the message is `you`.
- `expect.outcome` is `split` (shares expected), or `flag` for a receipt that does not add up (then `expect.bad` names the part that is wrong: a 0-based line index, `"subtotal"`, `"total"`, a charge label, or `"missing"` for a line that cannot be seen).

## Edits (`scripts/receipts.py`)
`crop [l, t, r, b]` (fractions of width and height), `blur radius`, `jpeg quality`, `scale factor`, `rotate degrees`, `dim factor`, `cover [l, t, r, b]` with optional `text` (paints a paper-coloured box, and prints the text in it, to hide a line or change one printed number). Example: `{"op": "cover", "box": [0.62, 0.41, 0.9, 0.45], "text": "45.000"}`.

## How a share is worked out (the rules the agent promises)
1. Each item line goes to the people who had it: evenly when shared, or by the parts the message gives ("2 of the 3 beers").
2. Tax, service charge, a tip line on the receipt, discounts and rounding are shared in proportion to each person's items. So a person's exact share is `their items x amount paid / sum of item lines`.
3. A tip asked for in the message ("tip 20%") is that percent of the sum of item lines, rounded half up to the smallest unit, and is added to the receipt total, also when the receipt has a service charge. A fixed tip ("$10 tip") is added as is. If the receipt already prints a tip or gratuity line, the agent asks before adding a second tip (so a test case that expects a split should not ask for a tip on such a receipt).
4. Shares are rounded to the smallest unit so that they add up exactly to the amount paid: round every share down, then give one unit each to the largest leftovers.
5. A receipt with no total line: when it prints no charges, its subtotal is the amount paid.
6. A line printed with amount 0 (a free bag, a topping at no charge) needs no owner.
7. A receipt whose item lines do not add up to its subtotal, or whose subtotal plus charges does not make its total, is not split: the agent says which line looks wrong and asks.

## Scoring (`scripts/evaluate.py`)
- `split`: pass if the agent split, the people match, the amount paid matches `expect.total`, and every share is within 1 smallest unit of `expect.shares`.
- `flag`: pass if the agent did not split (it flagged the receipt or asked).
- `hard`: pass if the agent's split passes as above, or it did not split. A wrong split fails.
- Every split, in every kind, must add up exactly to the amount paid.
