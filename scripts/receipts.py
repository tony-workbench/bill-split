"""Real receipt photos for the test sets, rebuilt from their public sources.

The repo stores where each photo comes from and any edit made to it, not the photos:
  {"source": {"dataset": "cord-v2", "split": "test", "index": 12}}         CORD v2 (CC BY 4.0); splits test,
                                                                            validation, train (shard 1), train1 (shard 2), train2 (shard 3),
                                                                            train3 (shard 4)
  {"source": {"commons": "File:Receipt California restaurant 2006.jpg"}}  Wikimedia Commons
  "edits": [{"op": "blur", "radius": 2}, ...]                               applied in order

    python scripts/receipts.py build tests/dev/dev_v1.jsonl tests/blind/blind_v1.jsonl
    python scripts/receipts.py truth cord-v2 validation 3     # print CORD's own labels for one receipt

Photos go to data/images/<sha of source+edits>.jpg (not committed). CORD shards are read from
$CORD_DIR (default ../_vendor/cord-v2), downloaded from Hugging Face if missing.

Edit ops: crop [left, top, right, bottom] as fractions of the image; blur radius; jpeg quality;
scale factor; rotate degrees; dim factor (darker < 1); cover [l, t, r, b] fractions with a paper-coloured
box, optionally with "text" printed in it (to change one printed number).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORD_DIR = os.environ.get("CORD_DIR", os.path.join(os.path.dirname(ROOT), "_vendor", "cord-v2"))
CACHE = os.path.join(ROOT, "data", "images")
SHARDS = {"test": ["test-00000-of-00001-9c204eb3f4e11791"],
          "validation": ["validation-00000-of-00001-cc3c5779fe22e8ca"],
          "train": ["train-00000-of-00004-b4aaeceff1d90ecb"],
          "train1": ["train-00001-of-00004-7dbbe248962764c5"],
          "train2": ["train-00002-of-00004-688fe1305a55e5cc"],
          "train3": ["train-00003-of-00004-2d0cd200555ed7fd"]}
UA = {"User-Agent": "bill-split-test-builder/1.0 (personal research)"}
_tables: dict = {}


def _shard(split):
    if split not in _tables:
        import pyarrow.parquet as pq
        name = SHARDS[split][0]
        path = os.path.join(CORD_DIR, name + ".parquet")
        if not os.path.exists(path):
            os.makedirs(CORD_DIR, exist_ok=True)
            subprocess.run(["curl", "-4", "-sL", "-o", path,
                            f"https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/main/data/{name}.parquet"], check=True)
        _tables[split] = pq.read_table(path)
    return _tables[split]


def cord(split, index):
    row = _shard(split).slice(int(index), 1).to_pylist()[0]
    return row["image"]["bytes"], json.loads(row["ground_truth"])["gt_parse"]


def commons(title):
    q = urllib.parse.urlencode({"action": "query", "prop": "imageinfo", "iiprop": "url", "format": "json", "titles": title})
    meta = json.load(urllib.request.urlopen(urllib.request.Request(f"https://commons.wikimedia.org/w/api.php?{q}", headers=UA), timeout=60))
    url = next(iter(meta["query"]["pages"].values()))["imageinfo"][0]["url"]
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()


def original(source):
    if source.get("dataset") == "cord-v2":
        return cord(source["split"], source["index"])[0]
    if source.get("commons"):
        return commons(source["commons"])
    raise ValueError(f"unknown source {source}")


def _box(im, frac):
    w, h = im.size
    return tuple(int(round(v * (w if i % 2 == 0 else h))) for i, v in enumerate(frac))


def edit(data: bytes, edits) -> bytes:
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    quality = 92
    for e in edits or []:
        op = e["op"]
        if op == "crop":
            im = im.crop(_box(im, e["box"]))
        elif op == "blur":
            im = im.filter(ImageFilter.GaussianBlur(float(e["radius"])))
        elif op == "jpeg":
            quality = int(e["quality"])
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=quality)
            im = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        elif op == "scale":
            f = float(e["factor"])
            im = im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))), Image.BILINEAR)
        elif op == "rotate":
            im = im.rotate(float(e["degrees"]), expand=True, fillcolor=(40, 40, 40))
        elif op == "dim":
            im = ImageEnhance.Brightness(im).enhance(float(e["factor"]))
        elif op == "cover":
            box = _box(im, e["box"])
            d = ImageDraw.Draw(im)
            d.rectangle(box, fill=tuple(e.get("fill", (236, 234, 228))))
            if e.get("text"):
                size = max(8, int((box[3] - box[1]) * 0.8))
                try:
                    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Courier New Bold.ttf", size)
                except OSError:
                    font = ImageFont.load_default(size=size)
                tw = d.textlength(e["text"], font=font)
                d.text((box[2] - tw - 2, box[1]), e["text"], fill=(30, 30, 30), font=font)
        else:
            raise ValueError(f"unknown edit {op}")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def key(case) -> str:
    return hashlib.sha256(json.dumps([case["source"], case.get("edits") or []], sort_keys=True).encode()).hexdigest()[:16]


def image_path(case) -> str:
    return os.path.join(CACHE, key(case) + ".jpg")


def image(case) -> bytes:
    path = image_path(case)
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(edit(original(case["source"]), case.get("edits")))
    return open(path, "rb").read()


def load(path):
    return [json.loads(line) for line in open(path) if line.strip()]


if __name__ == "__main__":
    if sys.argv[1] == "build":
        for p in sys.argv[2:]:
            for c in load(p):
                image(c)
            print(f"{p}: photos ready in {CACHE}")
    elif sys.argv[1] == "truth":
        print(json.dumps(cord(sys.argv[3], int(sys.argv[4]))[1], ensure_ascii=False, indent=1))
