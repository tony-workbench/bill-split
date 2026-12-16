# Testing

## How a number is made
1. A separate writer, who never saw the prompts or the code, picks real receipt photos from [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) (Indonesian shops and restaurants, CC BY 4.0), looks at each one, writes what it really says, writes a message like a person splitting the bill, and works out the shares with their own calculator (`tests/blind/writer_calc_v*.py`) from the rules in [test-sets.md](test-sets.md).
2. The agent runs once over the set with the real models (`scripts/evaluate.py`). Code scores every case against the writer's answer: the right people, the right amount paid, every share within one smallest unit.
3. Once a set has been scored and its misses looked at, it becomes tuning material (`tests/tuning/`) and a new writer makes a new set. `tests/test_blind_is_unseen.py` checks that the current set shares no photo with the dev or tuning sets.

Kinds: **clean** (ordinary receipt), **tip_line** (the receipt prints a service charge or tip), **shared** (dishes shared, unevenly too, some with a tip asked for), **doesnt_add_up** (the photo was edited so it no longer adds up: a line hidden or one number changed; it must not be split), **hard** (blurred, dark, low quality, small or tilted; a correct split or a question both pass, a wrong split fails).

## Rounds
Each round: a new writer, a new set of receipts, one run, then the misses examined and fixed. The last row is the current unseen set; the earlier two are now tuning material (`tests/tuning/`).

| Round | Set | clean | tip_line | shared | doesnt_add_up | hard | Splits adding up | Bad reads caught |
|---|---|---|---|---|---|---|---|---|
| 1 | `blind_v1` (CORD test, train shard 1) | 25/26 | 26/26 | 22/26 | 25/26 | 26/26 | 99 of 99 | 27 of 28 |
| 2 | `blind_v2` (CORD test, train shards 1-2) | 26/26 | 25/26 | 24/26 | 26/26 | 26/26 | 101 of 101 | 29 of 29 |
| 3 | `blind_v3` (CORD train shards 3-4), current | 26/26 | 26/26 | 26/26 | 25/26 | 26/26 | 105 of 105 | 25 of 26 |

Results: [`data/eval/rounds/`](../data/eval/rounds/) for rounds 1-2, [`data/eval/blind_v3.json`](../data/eval/blind_v3.json) for round 3. No round ever split a receipt into shares that did not add up to the total. Every miss in rounds 1 and 2 was a question asked where the writer expected a split; none was a wrong split.

### What the misses taught
- Round 1, four shared cases: a tip asked for on a receipt with a printed service charge got a "second tip?" question. Now only a printed tip or gratuity line triggers that question; a tip on top of a service charge is added.
- Round 1, one clean case: a receipt with a subtotal and no total line. Now, when nothing is added after the subtotal, the subtotal is what is paid.
- Round 1, one bad read missed: a number covered with a grey box was read as the digit underneath.
- Round 2, one tip_line case: a member discount printed above the subtotal. Now code accepts a charge on either side of the subtotal when both sums are exact.
- Round 2, one shared case: a large-type total with a broken digit ("5 ,000"). The reader now writes `?` for a digit it cannot see; when exactly one digit makes the receipt add up, code uses it and says so in the reply.
- Round 2, one shared case: the total line hidden by the dataset's own blur. Asking is right here; the case stays a miss.
- Round 3, one bad read missed: a subtotal edited from 126,948 to 128,948. The reader marked that digit unclear ("6 or 8"), and code filled in the only digit that adds up. The shares were right for the amount paid, but the edited subtotal was not flagged. This is the cost of the one-digit rule above.

The set used while writing the prompts (`tests/dev/dev_v1.jsonl`, 30 receipts from CORD's validation split): 30/30 on the final code.

## Models
Photos are read by Gemini (`google/gemini-4-hydrogen`) through fal.ai. People are mapped by ASI:One `asi1`; when the shared `asi1` request quota is used up, the same prompt goes to the vision model instead, and every result file records which model answered (`mapped_by`).
