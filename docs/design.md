# Design

## The rule: the model reads, code decides
Two model calls copy words into fields. Everything that touches money is plain code.

| Step | Who | What | Where |
|---|---|---|---|
| Read the photo | vision model (Gemini via fal.ai) | copies each line (item, quantity, price), the subtotal, every charge (tax, service, tip, discount, rounding) and the total, character for character; told never to fix a number | `bill_split/read.py` |
| Check it adds up | code | items = subtotal (when printed), subtotal + charges = total, in whole smallest units | `bill_split/money.py` `check()` |
| Say which line is wrong | code | the gap, and the one line (or the two or three) that a one-digit slip, a dropped digit or swapped neighbours would explain | `money.py` `suspects()` |
| Who had what | ASI:One `asi1` (Gemini when the shared asi1 quota is used up) | maps the person's words to line numbers, people, uneven parts, a tip they asked for, habits to keep | `bill_split/people.py` |
| Split | code | shared lines evenly or by parts; tax, service, tip and discounts in proportion to each person's items; largest-remainder rounding to the exact total | `money.py` `split()` |
| Ask instead of guessing | code | a line nobody had, a price it cannot read, a tip over 50%, a tip on top of a printed tip | `bill_split/split.py` `settle()` |

## Printed amounts
`money.parse()` turns "45.000", "Rp 3.600", "$1,250.00" or "(2.00)" into whole smallest units. A separator followed by three digits is a thousands separator; a final separator followed by one or two digits is the decimal point. Whether a receipt has cents is decided once per receipt, from all its amounts. An amount that does not fit (letters only, odd separators, cents on a receipt without cents) is a question to the user, not a guess.

## Rules for unusual receipts
- No total line and no charges: the subtotal is what is paid.
- A charge printed above the subtotal (a member discount, say): the order on paper is unknown to code, so a reading adds up if the charges can be split into "before the subtotal" and "after" with both sums exact.
- A discount printed right under one item goes with that item (folded into its line, never below zero). A discount on the whole bill is shared in proportion.
- One unreadable digit: the model writes `?` for it. If it is the only unreadable digit and exactly one digit 0-9 makes the receipt add up, code uses it and the reply says so. Two unreadable digits, or two digits that would fit: it asks.
- A tip asked for in the message is added on top of a service charge, but on top of a printed tip line it asks first.

## Splitting to the cent
A person's exact share is `their items x amount paid / sum of item lines`, as a fraction. Shares are rounded down, and the units left over go one each to the largest remainders (ties by name), so they add up to the amount paid exactly and no share is more than one unit from its exact value. `tests/test_money.py` checks this on 3,000 random receipts.

## Memory
"I always split with Ana and Ben, we always tip 20%": the people model quotes the words; code keeps a habit only if the quote is really in the message, then stores it in Agent Memory as the user's lasting value (`bill_split/memory_link.py`). The next bill recalls it: "usual crew" becomes Ana and Ben, and the usual tip (also one stated in this same message) is added only when the receipt has no tip or service line and the message asks for no other tip. A habit is never taken from what happened once.

## Chat and agents
- People: ASI:One chat (Chat Protocol). A photo arrives as a resource (Agentverse storage, or a `data:` image); other URLs are never fetched. Follow-up answers in the same chat ("the total is 249.82", "the fries were Ben's") reuse the open bill's reading.
- Agents: `SplitRequest` / `SplitReply` (`bill_split/protocol.py`). Chat replies also carry the result as JSON in `MetadataContent`.
- Price: 20 free receipts per sender, then packs through the Payment Protocol, checked on the Fetch.ai ledger (`bill_split/billing.py`).

## What it cannot catch
A misread that still adds up: two prices read as each other, or a misread item together with a misread subtotal that agrees with it. The reply lists every person's items so the person can see it. See [attacks](attacks.md).
