"""Fingerprint every source receipt used by a test set, so a test can see the same receipt under two names.
CORD v2 holds some receipts twice, as two photos in two splits (train 19 and test 70 are one bill).
A fingerprint has two parts: the amounts the bill prints (CORD's own labels), and a small hash of the photo.
  python scripts/fingerprints.py     writes tests/fingerprints.json"""
import glob
import io
import json
import os
import re
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
import receipts  # noqa: E402


def name(src: dict) -> str:
    return "/".join(str(src.get(k)) for k in ("dataset", "split", "index", "commons") if src.get(k) is not None)


def amounts(node) -> list[str]:
    if isinstance(node, dict):
        return [a for k in sorted(node) for a in (amounts(node[k]) if k != "nm" else [])]
    if isinstance(node, list):
        return [a for x in node for a in amounts(x)]
    digits = re.sub(r"\D", "", str(node))
    return [digits] if len(digits) >= 3 else []


def photo_hash(data: bytes) -> str:
    """Difference hash, 16x16: the same photo re-encoded or slightly cropped stays within a few bits."""
    im = Image.open(io.BytesIO(data)).convert("L").resize((17, 16))
    px = im.load()
    return f"{int(''.join('1' if px[x, y] > px[x + 1, y] else '0' for y in range(16) for x in range(16)), 2):064x}"


def fingerprint(src: dict) -> dict:
    if src.get("dataset") != "cord-v2":
        return {"amounts": [], "photo": photo_hash(receipts.original(src))}
    data, labels = receipts.cord(src["split"], src["index"])
    return {"amounts": sorted(set(amounts(labels))), "photo": photo_hash(data)}


def same_receipt(a: dict, b: dict) -> bool:
    """Same bill if the photos are near-identical, or the printed amounts are (nearly) the same set."""
    if bin(int(a["photo"], 16) ^ int(b["photo"], 16)).count("1") <= 12:
        return True
    A, B = set(a["amounts"]), set(b["amounts"])
    return len(A) >= 3 and len(B) >= 3 and len(A & B) / len(A | B) >= 0.8


if __name__ == "__main__":
    out = {}
    for path in sorted(glob.glob("tests/*/*.jsonl")):
        for line in open(path):
            if line.strip():
                src = json.loads(line)["source"]
                out.setdefault(name(src), fingerprint(src))
    open("tests/fingerprints.json", "w").write(
        "{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(out.items())) + "\n}\n")
    print(f"{len(out)} receipts")
