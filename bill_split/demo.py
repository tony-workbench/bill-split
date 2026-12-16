"""Replay the recorded real run (data/run.json) with no key, and re-check every split in it with code."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def replay(path=os.path.join(ROOT, "data", "run.json")):
    run = json.load(open(path))
    print(f"Recorded run: Bill Split and Agent Memory over Fetch.ai; photos read by {run['vision_model']}, "
          f"people mapped by {run['text_model']}.\n")
    for s in run["steps"]:
        photo = f" [photo: {s['photo']}]" if s.get("photo") else ""
        print(f"You{photo}: {s['user_says']}")
        print(f"Bill Split: {s['reply']}")
        r = s.get("result") or {}
        if r.get("status") == "split":
            total = sum(x["amount"] for x in r["shares"])
            print(f"  check: shares add up to {total} = total {r['total']}: {'yes' if total == r['total'] else 'NO'}")
        print()
