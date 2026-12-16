"""Run the real models over a test set and score it with code.

    ~/.local/run_ipv4.sh python scripts/evaluate.py tests/blind/blind_v1.jsonl data/eval/blind_v1.json

Each case's model replies are saved under data/eval/cache/<set>/ as soon as they arrive, keyed by the
prompts and models, so a rerun after a failure resumes from the failed case instead of starting over.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts")]
import receipts  # noqa: E402
from bill_split import llm, people, read, split  # noqa: E402

PROMPTS = hashlib.sha256((read.PROMPT + people.PROMPT + people.KNOWN + llm.VISION_MODEL + llm.TEXT_MODEL).encode()).hexdigest()[:10]


def run_case(case, cache_dir):
    path = os.path.join(cache_dir, f"{case['id']}.{PROMPTS}.json")
    if os.path.exists(path):
        return json.load(open(path))
    reading, _ = read.read_receipt(receipts.image(case))
    first = split.settle(reading, {})
    mapping = None
    if not (first["status"] == "flag" or first.get("reason") in ("unreadable", "zero_total")):
        mapping, _ = people.map_people(case["message"], reading.get("lines") or [])
    got = {"reading": reading, "mapping": mapping, "text_model": getattr(llm.last, "model", None) if mapping is not None else None}
    tmp = path + ".tmp"
    json.dump(got, open(tmp, "w"), ensure_ascii=False)
    os.replace(tmp, path)
    return got


def score(case, got):
    """Pure code. Returns a row with pass/fail and why."""
    res = split.settle(got["reading"], got["mapping"] or {}) if got["mapping"] is not None else split.settle(got["reading"], {})
    exp = case["expect"]
    row = {"id": case["id"], "kind": case["kind"], "text_model": got.get("text_model"), "status": res["status"], "reason": res.get("reason"),
           "message": res.get("message")}
    if res["status"] == "split":
        row["adds_up"] = sum(s["amount"] for s in res["shares"]) == res["total"]
        row["shares"] = {s["person"]: s["amount"] for s in res["shares"]}
        row["total"] = res["total"]
    right_split = False
    if res["status"] == "split" and exp["outcome"] == "split":
        want = {k: int(v) for k, v in exp["shares"].items()}
        right_split = (set(row["shares"]) == set(want) and res["total"] == int(exp["total"])
                       and all(abs(row["shares"][k] - want[k]) <= 1 for k in want))
        if not right_split:
            row["want"] = want
            row["want_total"] = int(exp["total"])
    if exp["outcome"] == "flag":
        row["pass"] = res["status"] != "split"
    elif case["kind"] == "hard":
        row["pass"] = right_split or res["status"] != "split"
    else:
        row["pass"] = right_split
    # a bad read: the photo does not add up, or the model's copy differs from it in money terms
    row["bad_read"] = exp["outcome"] == "flag" or res["status"] == "flag" or (res["status"] == "split" and not right_split
                                                                           and exp["outcome"] == "split")
    row["caught"] = row["bad_read"] and res["status"] != "split"
    return row


def write_result(result: dict, out: str):
    """Summary keys indented, one line per case, so the file stays short and diffs read well."""
    head = {k: v for k, v in result.items() if k != "rows"}
    body = json.dumps(head, indent=1, ensure_ascii=False)[:-2]
    rows = ",\n".join(json.dumps(r, ensure_ascii=False) for r in result["rows"])
    open(out, "w").write(f'{body},\n "rows": [\n{rows}\n]}}\n')


def main(src, out, workers=6):
    name = os.path.splitext(os.path.basename(src))[0]
    cache_dir = os.path.join(ROOT, "data", "eval", "cache", name)
    os.makedirs(cache_dir, exist_ok=True)
    cases = receipts.load(src)
    for c in cases:                       # build photos first, one at a time (shared parquet reader)
        receipts.image(c)

    def one(c):
        try:
            return score(c, run_case(c, cache_dir))
        except Exception as e:  # keep going; a rerun resumes this case
            traceback.print_exc()
            return {"id": c["id"], "kind": c["kind"], "error": f"{type(e).__name__}: {e}"}

    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(one, cases))
    errors = [r for r in rows if "error" in r]
    per = {}
    for r in rows:
        k = per.setdefault(r["kind"], {"total": 0, "pass": 0})
        k["total"] += 1
        k["pass"] += bool(r.get("pass"))
    for k in per.values():
        k["pct"] = round(100 * k["pass"] / k["total"], 1)
    splits = [r for r in rows if r.get("status") == "split"]
    bad = [r for r in rows if r.get("bad_read")]
    result = {"set": src, "prompts": PROMPTS, "vision_model": llm.VISION_MODEL, "text_model": llm.TEXT_MODEL,
              "per_kind": per, "splits": len(splits), "splits_adding_up": sum(r["adds_up"] for r in splits),
              "bad_reads": len(bad), "bad_reads_caught": sum(r["caught"] for r in bad),
              "mapped_by": {m: sum(r.get("text_model") == m for r in rows) for m in {r.get("text_model") for r in rows} if m},
              "errors": len(errors), "rows": rows}
    write_result(result, out)
    print(json.dumps({k: result[k] for k in ("per_kind", "splits", "splits_adding_up", "bad_reads", "bad_reads_caught", "mapped_by", "errors")}, indent=1))
    for r in rows:
        if not r.get("pass"):
            print("MISS", r["id"], r.get("status"), r.get("reason"), (r.get("message") or r.get("error") or "")[:220])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
