"""Map the people in the user's message to receipt lines with ASI:One. The model only maps; split.py decides."""
from __future__ import annotations

from . import llm

FIELDS = ("split_with", "usual_tip")

PROMPT = """You help split a restaurant bill. You get the numbered lines of a receipt and the message the person paying sent about who had what. Write down who had each line, as the message says it. You do no arithmetic.

The person who sent the message is "you" (they may say I, me, my, myself).
{known}
Return JSON only:
{{"people": every person who pays a share, as short lowercase first names, "you" for the sender,
 "lines": [{{"line": line number, "who": [names], "parts": null, or numbers when the message says the line is shared unevenly (for example 2 of 3 beers: [2, 1] in the same order as who)}}],
 "rest": null, or the names who share every line the message does not give to anyone, when the message says so ("we split the rest", "everything else is shared"),
 "tip": null, or {{"percent": "20"}} or {{"amount": "10.00"}} if the message asks to add a tip (when a later message takes the tip back, for example "no, no extra tip", it is null),
 "fixes": [{{"what": a line number, "subtotal", "total", or "charge: " + the charge's label as the user names it (for example "charge: tax"), "amount": as the user wrote it}}] when the user says the receipt actually shows a different amount, else [],
 "tip_confirmed": true only if the message says yes to a tip question (for example "yes, add it on top", "yes, 60% is right"), else false,
 "remember": null, or what the user says is their lasting habit, to keep for next time: {{"split_with": the people they say they usually or always split with, as written, or null, "usual_tip": the tip they say they usually or always give (for example "20%"), or null, "evidence": the shortest quote from the message that says it}},
 "unclear": [lines or names the message leaves open, in a few words]}}

How to read it:
- Match the message to the lines by meaning, also when the words differ ("the pasta" for "SPAGHETTI CARBONARA", "drinks" for every drink line, "the beers" for both beer lines). One phrase can cover several lines.
- "Ben and I split the pizza" gives that line to ben and you, evenly. "We all shared" or "split everything" means every person.
- A person mentioned only as not eating or not paying is not in "people".
- Leave a line out of "lines" if the message does not say who had it; do not guess. Put it in "unclear" unless "rest" covers it.
- A tip the message asks for is "tip"; a tip or service line already on the receipt is not.
- "remember" is only for habits the user states ("we always tip 20%", "I usually split with Ana and Ben"), never for what happened this one time."""

KNOWN = "People this user usually splits with: {names}. If the message refers to them as a group (\"the usual\", \"the gang\", \"same people\"), they are all in \"people\".\n"


def lines_text(lines: list[dict]) -> str:
    return "\n".join(f"{i + 1}. {l.get('item') or '?'}" + (f" (x{l['qty']})" if l.get("qty") not in (None, "", "1") else "")
                     + f" {l.get('price')}" for i, l in enumerate(lines))


def map_people(message: str, lines: list[dict], usual: str | None = None) -> tuple[dict, str]:
    """usual: who the user usually splits with, as they said it (from Agent Memory)."""
    known = KNOWN.format(names=usual) if usual else ""
    raw = llm.call("text", [
        {"role": "system", "content": PROMPT.format(known=known)},
        {"role": "user", "content": f"Receipt lines:\n{lines_text(lines)}\n\nMessage: {message}"},
    ])
    data = llm.parse_json(raw)
    data.setdefault("people", [])
    data.setdefault("lines", [])
    return data, raw


def habits(message: str, mapping: dict | None) -> dict:
    """{"split_with": text, "usual_tip": text} the user stated as a habit, only if the quoted words are in the message."""
    r = (mapping or {}).get("remember") or {}
    quote = " ".join(str(r.get("evidence") or "").lower().split())
    if not quote or quote not in " ".join(message.lower().split()):
        return {}
    out = {}
    for k in FIELDS:
        v = r.get(k)
        text = ", ".join(map(str, v)) if isinstance(v, list) else str(v or "")
        if text.strip() and text.strip().lower() not in ("null", "none"):
            out[k] = text.strip()
    return out
