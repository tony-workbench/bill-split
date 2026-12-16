"""One receipt photo and one message in, everyone's share (or a question) out.

    read the photo (vision model copies) -> check it adds up (code) -> map people (ASI:One) -> split (code)
"""
from __future__ import annotations

from . import split
from .people import habits, map_people
from .read import read_receipt


def split_bill(image: bytes | None, message: str, usual_people: str | None = None,
               usual_tip: str | None = None, reading: dict | None = None) -> dict:
    """reading: pass one copied earlier (the user's follow-up answers reuse it instead of reading again)."""
    follow_up = reading is not None                   # a reply may correct an amount, so always map it
    if reading is None:
        reading, _ = read_receipt(image)
    first = split.settle(reading, {})                  # does it add up? nothing to ask a model if not
    if not follow_up and (first["status"] == "flag" or first.get("reason") in ("unreadable", "zero_total")):
        return {"reading": reading, "mapping": None, **first}
    mapping, _ = map_people(message, reading.get("lines") or [], usual_people)
    keep = habits(message, mapping)                    # a habit stated now ("we always tip 20%") counts already,
    usual_tip = keep.get("usual_tip") or usual_tip     # with the same rules as a remembered one
    return {"reading": reading, "mapping": mapping, "keep": keep, **split.settle(reading, mapping, usual_tip)}
