# Receipt photos

## Photos in this folder (used by the recorded run and the page)
| File | Source | Author | License |
|---|---|---|---|
| `loro-di-napoli.jpg` | [File:L'Oro di Napoli - January 2025 - Sarah Stierch 22.jpg](https://commons.wikimedia.org/wiki/File:L%27Oro_di_Napoli_-_January_2025_-_Sarah_Stierch_22.jpg) | Sarah Stierch | CC0 |
| `taqueria-maria.jpg` | [File:Taqueria Maria - January 2025 - Sarah Stierch 10.jpg](https://commons.wikimedia.org/wiki/File:Taqueria_Maria_-_January_2025_-_Sarah_Stierch_10.jpg) | Sarah Stierch | CC0 |
| `boulevard.jpg` | [File:Receipt California restaurant 2006.jpg](https://commons.wikimedia.org/wiki/File:Receipt_California_restaurant_2006.jpg) | Peter Merholz | CC BY-SA 2.0 |

The first two are resized to 1000 px; the third is the original 300 px file. On each, the printed date and time is blurred; nothing else is edited.

## Photos in the test sets (not stored here)
The test sets use [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) (Clova AI, CC BY 4.0): real receipts photographed in Indonesian shops and restaurants. `tests/dev/` uses only its `validation` split. The unseen sets use the `test` split and the `train` shards; each new set takes receipts no earlier set used (`tests/check_unseen.py` also catches a bill photographed twice under two names). `python scripts/receipts.py build <set>.jsonl` downloads the shard and rebuilds each photo, with the case's edits (blur, low quality, a covered or changed number) applied.
