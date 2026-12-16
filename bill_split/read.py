"""Copy a receipt photo into fields with a vision model. The model only copies; money.py decides."""
from __future__ import annotations

import io

from PIL import Image, ImageOps

from . import llm, split

PROMPT = """You copy a restaurant or shop receipt from a photo into JSON, exactly as printed. You do not do any arithmetic and you never fix numbers so they add up: someone else checks the sums, and a copied mistake is caught there, while a "fixed" number hides it.

Return JSON only:
{"currency": ISO code if the receipt or its place makes it clear, else null,
 "lines": [{"item": name as printed, "qty": quantity as printed or null, "price": the line's amount as printed}],
 "subtotal": the printed subtotal or null if there is none,
 "charges": [{"label": as printed, "kind": "tax" | "service" | "tip" | "discount" | "rounding" | "other", "amount": as printed, "included": true if the receipt says this amount is already inside the prices or the subtotal}],
 "total": the amount the customer has to pay, as printed, or null,
 "unclear": [short notes on any amount you could not read for sure]}

What goes where:
- lines are the things that were ordered. Use the amount printed on the item's own row (the row's total, not the unit price, when both are printed). Add-ons, toppings or extras with their own price are lines too. A row printed without any amount is left out.
- charges are the amounts between the items and the total that change what is paid: tax, service charge, tip or gratuity, discounts, rounding. A tax or VAT amount printed only for information because prices already include it is a charge with "included": true.
- A discount printed right under one item and only for that item is a line of its own with the negative amount; a discount on the whole bill is a charge.
- Payments are not charges: cash tendered, change, card payment, amount paid, points or balance are left out.
- Copy every amount character for character with its separators (for example "45.000", "1,250.00", "(2.00)", "-5.000").
- If a number is blurred, cut off or covered, copy what you can see, write ? for each digit you cannot see (for example "5?,000"), and say so in "unclear"; never guess a digit."""


def prepare(data: bytes, max_side: int = 2000) -> bytes:
    """Upright, at most max_side pixels, JPEG."""
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90)
    return out.getvalue()


def read_receipt(image: bytes) -> tuple[dict, str]:
    """(fields, raw reply)."""
    raw = llm.call("vision", [{"role": "user", "content": [{"type": "text", "text": PROMPT}, llm.image_part(prepare(image))]}])
    data = llm.parse_json(raw)
    data.setdefault("lines", [])
    data.setdefault("charges", [])
    return split.fold_item_discounts(data), raw
