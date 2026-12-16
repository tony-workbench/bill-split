# Start here

## 1 minute
Open the [live page](https://tony-workbench.github.io/bill-split/). A real receipt, three people: the lines go to whoever had them, tax and tip follow, and the shares add up to the total. Click "Bad read" for a receipt that doesn't add up.

## 5 minutes, no key
```bash
python3.13 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python -m bill_split demo      # the recorded real run, message by message, each split re-checked
python -m bill_split attack    # the attack table
./verify.sh                    # every test, and every number in the README recounted
```

## 15 minutes, with keys
Keys live in your environment (`FAL_KEY_B64` for the vision model, `ASI_ONE_API_KEY` for `asi1`).
```bash
python -m bill_split split data/receipts/loro-di-napoli.jpg "Ana had the meatballs, Ben and I split the margherita, tip 20%"
BILL_SPLIT_SEED=... python -m bill_split serve            # on Agentverse (mailbox); chat with it in ASI:One
python scripts/evaluate.py tests/blind/blind_v3.jsonl data/eval/blind_v3.json   # rerun the unseen test
```
`scripts/receipts.py build <set>.jsonl` rebuilds the test photos from CORD v2 first (it downloads the dataset shards).

## Where things are
- `bill_split/read.py`: the vision model copies the receipt into fields.
- `bill_split/people.py`: `asi1` maps "who had what" to receipt lines.
- `bill_split/money.py`: parsing amounts, the add-up check, the split. No model.
- `bill_split/split.py`: the decisions: split, flag a receipt that doesn't add up, or ask.
- `bill_split/agent.py`: the Fetch.ai agent (chat, `SplitRequest`, payments); `bill_split/memory_link.py`: Agent Memory.
- `examples/record_run.py`: the recorded run, three agents over Fetch.ai.
- `tests/blind/`: the unseen set and its writer's own calculator; `tests/tuning/`: earlier unseen sets, now tuning material.

## What to check
| What | Where to see it | Command or test |
|---|---|---|
| Built on Fetch.ai: Chat Protocol, Payment Protocol, own message for agents | `bill_split/agent.py`, `docs/LISTING.md` | `tests/test_agent.py` |
| The model reads, code decides | `docs/design.md` | `tests/test_split.py` |
| Shares add up to the total exactly | `bill_split/money.py` | `tests/test_money.py` (3,000 random receipts) |
| A receipt that doesn't add up is never split | page step 5, `data/run.json` | `tests/test_split.py`, `docs/attacks.md` |
| Remembers people and the usual tip, told once | page step 4 | `tests/test_recorded_run.py` |
| Unseen test, scored by code | `docs/testing.md` | `tests/test_blind_is_unseen.py`, `./verify.sh` |
