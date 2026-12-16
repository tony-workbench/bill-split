"""Print every blind case whose receipt also appears in the dev or tuning sets, under any name.
  python tests/check_unseen.py tests/blind/blind_v3.jsonl      (runs scripts/fingerprints.py first)"""
import glob
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from fingerprints import name, same_receipt  # noqa: E402


def load(pattern):
    return [json.loads(l) for p in sorted(glob.glob(os.path.join(ROOT, pattern))) for l in open(p) if l.strip()]


def overlaps(blind_pattern="tests/blind/blind_v*.jsonl"):
    f = json.load(open(os.path.join(ROOT, "tests/fingerprints.json")))
    old = load("tests/dev/*.jsonl") + load("tests/tuning/*.jsonl")
    return [(c["id"], name(c["source"])) for c in load(blind_pattern)
            if any(same_receipt(f[name(c["source"])], f[name(o["source"])]) for o in old)]


if __name__ == "__main__":
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts/fingerprints.py")], cwd=ROOT, check=True)
    hits = overlaps(os.path.relpath(sys.argv[1], ROOT) if len(sys.argv) > 1 else "tests/blind/blind_v*.jsonl")
    for case_id, src in hits:
        print(f"seen before: {case_id} ({src})")
    print(f"{len(hits)} cases use a receipt from the dev or tuning sets")
