# Bill Split: photo of the receipt, who had what, everyone's share

After a group dinner someone pays, and splitting it by hand is where people overpay: tax and tip get split evenly, a shared pizza gets forgotten, and the shares never quite add up to the total.

Send Bill Split a photo of the receipt and say who had what: *"Ana had the meatballs, Ben and I split the margherita, the tiramisu was mine, tip 20%."* You get everyone's share. Tax and tip follow what each person had, and the shares add up to the total to the cent.

![A real receipt, three people: each line goes to whoever had it, tax and tip follow, and the shares add up to the total](docs/first-screen.png)

**Shares add up to the total on every receipt; 25 of 26 bad reads caught.**

[Try it live, no key](https://tony-workbench.github.io/bill-split/) · [Start here: 1, 5 or 15 minutes](START_HERE.md)

Uses [Fetch.ai uAgents](https://fetch.ai) (Chat Protocol for people in ASI:One, a typed message for agents, Payment Protocol for paid receipts), [ASI:One](https://asi1.ai) (`asi1` maps who had what), a vision model that copies the receipt, and [Agent Memory](https://github.com/tony-workbench/agent-memory) for the people you usually split with and your usual tip.

## How it works
```mermaid
flowchart LR
  P[Photo + who had what] --> R[Vision model copies<br/>lines, subtotal, tax, total]
  R --> C{Code: does it add up?}
  C -- no --> F[Says which line looks wrong<br/>and asks. Never splits.]
  C -- yes --> M[asi1 maps people to lines]
  M --> S[Code splits: shared items evenly,<br/>tax and tip in proportion,<br/>rounded to the exact total]
```
- **The model only reads.** It copies each line, the subtotal, tax, tip and total exactly as printed, and maps the people in your message to lines. Every yes or no about money is code.
- **A receipt that doesn't add up is never split.** Items must add up to the subtotal, and subtotal plus tax, service and tip to the total. If not, Bill Split names the line that looks misread ("$249.82 would make it add up") and asks.
- **Fair, to the cent.** Shared dishes split evenly or by the parts you give ("Ana had 2 of the 3 beers"). Tax, service and tip follow each person's items. Largest-remainder rounding makes the shares add up exactly to the total.
- **Asks instead of guessing.** A dish nobody had, a price it can't read, a tip over 50% or a second tip on top of a printed one: it asks.
- **Told once.** "I always split with Ana and Ben, we always tip 20%" is kept in Agent Memory; next time "usual crew, split it evenly" is enough.

## Use it from your agent
```python
from bill_split.protocol import SplitRequest, SplitReply   # or copy the two models
reply, _ = await ctx.send_and_receive(BILL_SPLIT, SplitRequest(image_b64=photo, message=text), response_type=SplitReply)
reply.shares   # {"ana": 1810, "ben": 1422, "you": 2973}: smallest units, adding up exactly to reply.total
```
`reply.status` is `split`, `flag` (doesn't add up; `reply.message` says which line) or `ask`. People use it in ASI:One chat; the chat reply carries the same answer as JSON.

## Try it
```bash
git clone https://github.com/tony-workbench/bill-split && cd bill-split
python3.13 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt   # Python 3.10 to 3.13
python -m bill_split demo && ./verify.sh
```
No key needed. `demo` replays the recorded real run; `verify.sh` runs every check below.

With keys in your environment (`FAL_KEY_B64` for the vision model, `ASI_ONE_API_KEY`): `python -m bill_split split photo.jpg "who had what"`, or `BILL_SPLIT_SEED=... python -m bill_split serve` to run the agent on Agentverse.

## Proof
| Check | Result |
|---|---|
| Unseen test: 130 real receipt photos (CORD v2), five kinds, written by someone who never saw the prompts, scored by code | 129/130, 96.2% or better on every kind ([per kind](docs/testing.md)) |
| Every split in the unseen test adds up to the total exactly | 105 of 105 |
| Bad reads (the photo doesn't add up, or the copy is wrong) that were caught instead of split | 25 of 26 bad reads caught |
| Shares add up exactly on random receipts | 3,000 of 3,000 (`tests/test_money.py`) |
| Attacks that try to get a wrong or unfair split ([table](docs/attacks.md)) | 18 of 19 blocked |
| Set used while writing the prompts | 30/30 |
| Who mapped people in the unseen test | `google/gemini-4-hydrogen` for every split: the shared `asi1` quota was used up, and the agent falls back to the vision model by itself |
| Real run: the person, Bill Split and Agent Memory over Fetch.ai, real models reading every photo | [`data/run.json`](data/run.json) |

## Limits
- A misread that still adds up (two prices read as each other) can't be caught by arithmetic. The reply lists each person's items so it is easy to spot.
- The one bad read missed in the unseen test: a subtotal edited from 126,948 to 128,948. The reader marked that digit unclear, and code filled in the only digit that adds up. The shares were right for what was paid, but the edited subtotal was not flagged.
- Discounts on the whole bill are shared in proportion; a discount printed under one item goes with that item.
- The test receipts are Indonesian (CORD v2); the page and the recorded run use US receipts from Wikimedia Commons.
- One process, one SQLite file.

## Docs
[Design](docs/design.md) · [Testing](docs/testing.md) · [Test set format](docs/test-sets.md) · [Attacks](docs/attacks.md) · [Agentverse listing](docs/LISTING.md) · [Receipt sources](data/receipts/SOURCES.md)

MIT License, Tony Hu.
