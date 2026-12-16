"""Collect every published number into data/proof.json from the files that produced it.

    python scripts/build_proof.py      (no key needed; reads data/eval and runs the attack table)
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tests.attacks import results  # noqa: E402

import glob  # noqa: E402

# the unseen set is the newest tests/blind/blind_v*.jsonl; older ones live in tests/tuning/
newest = max(glob.glob(os.path.join(ROOT, "tests", "blind", "blind_v*.jsonl")), key=lambda p: int(p.rsplit("_v", 1)[1][:-6]))
BLIND = os.path.basename(newest)[:-6]
blind = json.load(open(os.path.join(ROOT, "data", "eval", f"{BLIND}.json")))
assert blind["set"] == f"tests/blind/{BLIND}.jsonl", f"data/eval/{BLIND}.json is not the result for tests/blind/{BLIND}.jsonl"
dev = json.load(open(os.path.join(ROOT, "data", "eval", "dev_v1.json")))
run = json.load(open(os.path.join(ROOT, "data", "run.json")))
attacks = results()
per = blind["per_kind"]
total = sum(k["total"] for k in per.values())
passed = sum(k["pass"] for k in per.values())
low = min(k["pct"] for k in per.values())
proof = {
    "headline": f"Shares add up to the total on every receipt; {blind['bad_reads_caught']} of {blind['bad_reads']} bad reads caught.",
    "blind_set": blind["set"],
    "blind_cases": total,
    "blind_passed": passed,
    "blind_lowest_kind_pct": low,
    "blind_per_kind": per,
    "splits": blind["splits"],
    "splits_adding_up": blind["splits_adding_up"],
    "bad_reads": blind["bad_reads"],
    "bad_reads_caught": blind["bad_reads_caught"],
    "mapped_by": blind.get("mapped_by", {}),
    "vision_model": blind["vision_model"],
    "dev_cases": sum(k["total"] for k in dev["per_kind"].values()),
    "dev_passed": sum(k["pass"] for k in dev["per_kind"].values()),
    "attacks": len(attacks),
    "attacks_blocked": sum(b for _, b, _, _ in attacks),
    "run_steps": len(run["steps"]),
}
json.dump(proof, open(os.path.join(ROOT, "data", "proof.json"), "w"), indent=1)
print(json.dumps({k: proof[k] for k in ("headline", "blind_lowest_kind_pct", "attacks_blocked")}))
