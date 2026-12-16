"""Write tests/dev/dev_v1.jsonl: the set used while writing the prompts (CORD v2 validation split only).

    python tests/dev/build_dev.py

Truth comes from CORD's own labels; edits for receipts that don't add up use CORD's word boxes
to cover a price (or a whole item row) on the photo.
"""
import json
import os
import sys
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts")]
import cord_truth  # noqa: E402
import receipts  # noqa: E402
from bill_split import money, split  # noqa: E402

# (kind, index, message, people, lines {idx: [names] or {name: parts}}, tip, edit)
CASES = [
    ("clean", 0, "Ana had the ganache, I had the egg tart and Ben took the pizza toast", {0: ["ana"], 1: ["you"], 2: ["ben"]}, None, None),
    ("clean", 6, "the sausage bread is mine, Lia got the oreo green tea spread and Max the banana one", {0: ["you"], 1: ["lia"], 2: ["max"]}, None, None),
    ("clean", 11, "I had the sambal matah beef and the rice, Rina had the black pepper beef and the milkshake", {0: ["you"], 2: ["you"], 1: ["rina"], 3: ["rina"]}, None, None),
    ("clean", 19, "croque monsieur for Sam, egg tart for Jo, green tea is mine", {2: ["sam"], 1: ["jo"], 0: ["you"]}, None, None),
    ("clean", 39, "Dina had the egg perkedel set and the eggplant, Arif had the paru, I had the ati ampla and the water", {0: ["dina"], 1: ["dina"], 2: ["arif"], 3: ["you"], 4: ["you"]}, None, None),
    ("clean", 81, "steak and the soda pitcher were Kevin's, I had the creamy chicken, Nadia had the surimi and the chocolate drink", {4: ["kevin"], 3: ["kevin"], 2: ["nadia"], 0: ["nadia"], 1: ["you"]}, None, None),
    ("tip_line", 25, "Me: the soup dumplings and the iced tea. Wei: ha kao and both siomay. Lin: the hong kien and the noodles", {0: ["you"], 6: ["you"], 1: ["wei"], 2: ["wei"], 3: ["wei"], 4: ["lin"], 5: ["lin"]}, None, None),
    ("tip_line", 34, "Tom had the potatoes, Ella the truffle cream, I had carbonara, and the two teas were Ella's and mine", {0: ["tom"], 1: ["ella"], 2: ["you"], 3: ["ella", "you"]}, None, None),
    ("tip_line", 45, "aop seafood was Rob's, omurice mine, Rob had the earl grey and Kim the hot tea", {0: ["rob"], 1: ["you"], 2: ["rob"], 3: ["kim"]}, None, None),
    ("tip_line", 57, "seafood marinara for Joy, salmon for me, the lychee teas one each", {0: ["joy"], 1: ["you"], 2: ["joy", "you"]}, None, None),
    ("tip_line", 69, "soto medan is Budi's, gado-gado mine, soto betawi Sari's", {0: ["budi"], 1: ["you"], 2: ["sari"]}, None, None),
    ("tip_line", 70, "I had the karaage curry, Mei the lemon plate and the hot ocha", {0: ["you"], 1: ["mei"], 2: ["mei"]}, None, None),
    ("shared", 24, "we all shared everything, me, Kai and Zoe", {i: ["you", "kai", "zoe"] for i in range(6)}, None, None),
    ("shared", 59, "Ana, Ben and I shared the dim sum. The fish fillet was Ben's alone; Ana had 2 of the 5 teas and I had 3. split the rest", {3: ["ben"], 6: {"ana": 2, "you": 3}}, None, ["ana", "ben", "you"]),
    ("shared", 35, "Lee and I split the meatball and the pasta, Lee had the green tea crumble, the two brewed teas were mine", {0: ["lee", "you"], 1: ["lee", "you"], 2: ["lee"], 3: ["you"]}, None, None),
    ("shared", 79, "hotpot with Rani and Dodi, split everything three ways", {i: ["you", "rani", "dodi"] for i in range(7)}, None, None),
    ("shared", 14, "Ika had one of the two arem arem and I had the other, the kroket was mine. add 5.000 tip", {0: ["ika", "you"], 1: ["you"]}, {"amount": "5.000"}, None),
    ("shared", 62, "Fries split between me and Ade, burgers one each, the milo was Ade's. tip 15%", {0: ["you", "ade"], 1: ["you", "ade"], 2: ["ade"]}, {"percent": "15"}, None),
    ("doesnt_add_up", 11, "Rina had the black pepper beef, I had the rest", None, None, ("price", 1, "38.000")),
    ("doesnt_add_up", 39, "split it evenly with Dina and Arif", None, None, ("row", 2, None)),
    ("doesnt_add_up", 34, "Tom and I split everything", None, None, ("cat", "sub_total.tax_price", "28,758")),
    ("doesnt_add_up", 81, "Kevin had the steak, Nadia and I split the rest", None, None, ("cat", "total.total_price", "267,000")),
    ("doesnt_add_up", 52, "two of us, split it in half with Jo", None, None, ("price", 0, "4.000")),
    ("doesnt_add_up", 45, "Rob had the seafood and earl grey, the rest is mine", None, None, ("cat", "sub_total.subtotal_price", "250,000")),
    ("hard", 0, "Ana had the ganache, I had the egg tart and Ben took the pizza toast", {0: ["ana"], 1: ["you"], 2: ["ben"]}, None, [{"op": "blur", "radius": 2.2}]),
    ("hard", 15, "the arem arem were Tia's, the pastels mine", {0: ["tia"], 1: ["you"]}, None, [{"op": "scale", "factor": 0.45}, {"op": "jpeg", "quality": 18}]),
    ("hard", 57, "seafood marinara for Joy, salmon for me, the lychee teas one each", {0: ["joy"], 1: ["you"], 2: ["joy", "you"]}, None, [{"op": "dim", "factor": 0.45}, {"op": "rotate", "degrees": 5}]),
    ("hard", 69, "soto medan is Budi's, gado-gado mine, soto betawi Sari's", {0: ["budi"], 1: ["you"], 2: ["sari"]}, None, [{"op": "blur", "radius": 1.6}, {"op": "scale", "factor": 0.6}]),
    ("hard", 78, "water and iced tea for me, Gilang had the soto betawi and the rice", {0: ["you"], 1: ["you"], 2: ["gilang"], 3: ["gilang"]}, None, [{"op": "jpeg", "quality": 12}]),
    ("hard", 42, "cinnamon stix for Ava, cinnamon sugar for me, triple cheese for Noah", {0: ["ava"], 1: ["you"], 2: ["noah"]}, None, [{"op": "scale", "factor": 0.33}]),
]


def boxes(gt_full, pick):
    """Fractional [l, t, r, b] around the words of the CORD rows matching pick(row)."""
    size = gt_full["meta"]["image_size"]
    xs, ys = [], []
    for v in gt_full["valid_line"]:
        if pick(v):
            for w in v["words"]:
                q = w["quad"]
                xs += [q["x1"], q["x2"], q["x3"], q["x4"]]
                ys += [q["y1"], q["y2"], q["y3"], q["y4"]]
    pad = 3
    return [(min(xs) - pad) / size["width"], (min(ys) - pad) / size["height"],
            (max(xs) + pad) / size["width"], (max(ys) + pad) / size["height"]]


def full_gt(index):
    row = receipts._shard("validation").slice(index, 1).to_pylist()[0]
    return json.loads(row["ground_truth"])


def main():
    out = []
    count = {}
    for kind, idx, msg, lines, tip, extra in CASES:
        count[kind] = count.get(kind, 0) + 1
        gt = full_gt(idx)
        reading = cord_truth.to_reading(gt["gt_parse"])
        case = {"id": f"d-{kind}-{count[kind]:02d}", "kind": kind,
                "source": {"dataset": "cord-v2", "split": "validation", "index": idx}, "edits": [], "message": msg}
        if kind == "doesnt_add_up":
            how, where, text = extra
            menu_rows = sorted({v["group_id"] for v in gt["valid_line"] if v["category"] == "menu.price"})
            if how == "price":
                g = menu_rows[where]
                case["edits"] = [{"op": "cover", "box": boxes(gt, lambda v, g=g: v["category"] == "menu.price" and v["group_id"] == g), "text": text}]
            elif how == "row":
                g = menu_rows[where]
                case["edits"] = [{"op": "cover", "box": boxes(gt, lambda v, g=g: v["category"].startswith("menu.") and v["group_id"] == g)}]
            else:
                b = boxes(gt, lambda v, where=where: v["category"] == where)
                b[0] = b[2] - (b[2] - b[0]) * 0.4      # only the amount, at the right of the row
                case["edits"] = [{"op": "cover", "box": b, "text": text}]
            case["expect"] = {"outcome": "flag"}
        else:
            if kind == "hard":
                case["edits"] = extra
            p = split.parse_reading(reading)
            people = list(extra) if isinstance(extra, list) and kind == "shared" else []
            who = []
            for i in range(len(p["lines"])):
                w = lines.get(i) if isinstance(lines, dict) else None
                if w is None and people:
                    w = people
                if isinstance(w, list):
                    w = {n: 1 for n in w}
                who.append({n: Fraction(v, sum(w.values())) for n, v in w.items()} if w else {})
            items = sum(p["lines"])
            add = 0
            if tip and tip.get("percent"):
                add = int((Fraction(items) * int(tip["percent"]) / 100) + Fraction(1, 2))
            elif tip:
                add = money.parse(tip["amount"], p["decimals"])
            res = money.split(p["lines"], who, p["total"] + add)
            case["expect"] = {"outcome": "split", "total": str(p["total"] + add),
                              "shares": {k: str(v) for k, v in res["shares"].items()}}
        out.append(case)
    with open(os.path.join(ROOT, "tests", "dev", "dev_v1.jsonl"), "w") as fh:
        for c in out:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(count)


if __name__ == "__main__":
    main()
